def _register_in_tx(session, args: dict) -> dict:
    """事务内登记路径：前置校验 → 幂等查重 → insert → flush。

    本函数内任何 raise（含业务 ToolError）都会让 session.begin() 的 with 块
    异常退出即回滚——事务边界不依赖调用方记得 rollback，这是用
    with session.begin() 而不是手写 begin/commit/rollback 的原因。
    """
    sample = session.get(Samples, args["sample_id"])
    if sample is None or sample.tenant_id != args["tenant_id"]:
        # 前置校验（samples_impl create 镜像：receipt miss → 404）：他人租户行
        # 同样按 miss 处理，不向外确认「存在但不属于你」（隔离语义）
        raise _reject(
            "SAMPLE_NOT_FOUND", f"样品不存在: {args['sample_id']}",
            hint="先用 list_samples（第 17 章查询工具）定位有效样品主键",
        )
    existing = session.get(TestRecords, args["record_id"])
    if existing is not None:
        same_business = (
            existing.tenant_id == args["tenant_id"]
            and existing.sample_id == args["sample_id"]
            and existing.parameter_code == args["parameter_code"]
        )
        if same_business:
            # 幂等命中：同一幂等键 + 同一业务键 = 同一笔登记的重放。
            # 温柔拒绝——返回既有记录标识，调用方据此继续后续流程而不是
            # 当失败处理；零写入（连 updated_at 都不动，重放不留痕迹）
            return {
                "state": "IDEMPOTENT_REPLAY",
                "record": _record_row(existing),
                "note": "重复登记已折叠：返回既有记录，未产生新行",
            }
        # 幂等键撞车：同键不同载荷（他人租户的键，或同租户下键被复用）。
        # 这是真冲突不是重放——绝不能把别人的数据当「你登记过的」返回
        raise _reject(
            "RECORD_ID_TAKEN", f"record_id 已被占用: {args['record_id']}",
            hint="换一个新的 record_id 重试；该键对应的既有登记与本请求载荷不一致",
            taken_by_tenant=existing.tenant_id,
        )
    now = _now_iso()
    row = TestRecords(
        id=args["record_id"],
        tenant_id=args["tenant_id"],
        sample_id=args["sample_id"],
        parameter_code=args["parameter_code"],
        standard_code=args["standard_code"],
        requirement_code=args["requirement_code"],
        requirement=args["requirement"],
        result=args["result"],
        verdict=args["verdict"],
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    # 事务内显式 flush：让 parameter_code/standard_code 的外键违约在提交前
    # 显形（镜像实码「无业务前置校验，FK 撞库」语义——字典对不上由约束拦，
    # 工具层不再自建一套参数字典缓存）。违约 → IntegrityError → with 块回滚
    session.flush()
    return {"state": "CREATED", "record": _record_row(row)}


# （中略：_verdict_in_tx 见清单 18-5）

@server.tool()
def register_test_record(
    record_id: str,
    sample_id: str,
    parameter_code: str,
    requirement: str,
    result: str,
    standard_code: str | None = None,
    requirement_code: str | None = None,
    verdict: str | None = None,
    tenant_id: str = DEFAULT_TENANT,
) -> dict[str, object]:
    """登记一条检测记录（真实库，test_records 表；E116 POST /api/test-records 语义）。

    幂等键为 record_id（客户端生成，如 "TR-2026-1217-0001"）：首次登记返回
    state=CREATED；同一 record_id 重复提交返回既有记录 + state=IDEMPOTENT_REPLAY
    （不报错、不产生新行）。重试安全：网络超时后原样重发即可。

    Args:
        record_id: 检测记录主键，客户端生成的幂等键，全局唯一
        sample_id: 样品主键（samples.id，必须已存在且属于当前租户）
        parameter_code: 检测参数代码（须在检测字典 inspection_parameters 内，
            字典外值由外键约束拒绝并整体回滚）
        requirement: 检测要求文本（如 "28d 抗压强度 ≥ 30.0 MPa"）
        result: 检测结果文本（如 "34.2 MPa"）
        standard_code: 判定标准代码（可选，须在 inspection_standards 内）
        requirement_code: 要求编号（可选）
        verdict: 判定值（可选，pass/fail；留空表示待判定）
        tenant_id: 租户（默认家族 dev 租户；真实部署应取自鉴权上下文）
    """
    # 必填校验（契约必填层镜像：实码 400 前置）：四业务必填 + 幂等键非空。
    # 在事务外拦下，不占用连接——参数错误连开事务的资格都没有
    missing = [
        name for name, value in (
            ("record_id", record_id), ("sample_id", sample_id),
            ("parameter_code", parameter_code), ("requirement", requirement),
            ("result", result),
        ) if not str(value).strip()
    ]
    if missing:
        raise _reject(
            "INVALID_ARGUMENT", f"必填字段为空: {', '.join(missing)}",
            hint="四个业务必填（sample_id/parameter_code/requirement/result）与幂等键 record_id 均不能为空",
            missing=missing,
        )
    if verdict is not None and verdict not in VALID_VERDICTS:
        raise _reject(
            "INVALID_ARGUMENT", f"verdict 取值非法: {verdict!r}",
            hint=f"判定值只认 {'/'.join(VALID_VERDICTS)}（家族码表 ReceiptResult）；留空表示待判定",
        )
    args = {
        "record_id": record_id, "sample_id": sample_id,
        "parameter_code": parameter_code, "standard_code": standard_code,
        "requirement_code": requirement_code, "requirement": requirement,
        "result": result, "verdict": verdict, "tenant_id": tenant_id,
    }
    try:
        with SessionLocal() as session, session.begin():
            outcome = _register_in_tx(session, args)
    except IntegrityError as exc:
        # 约束违约（外键/主键）：with 块已异常退出即回滚，库内零残留。
        # 与「可重试的环境故障」分流：约束不修，重试必再拒
        raise _reject(
            "CONSTRAINT_REJECTED", f"写入被数据库约束拒绝: {type(exc).__name__}",
            hint="检查 parameter_code/standard_code 是否在检测字典内；"
                 "record_id 撞车时换新键重试",
        ) from exc
    except OperationalError as exc:
        raise _db_guard(exc, "连接") from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "写入") from exc
    return outcome