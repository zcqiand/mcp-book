def _verdict_in_tx(session, record_id: str, verdict: str, tenant_id: str) -> dict:
    """事务内判定路径：存在性前置校验 → 幂等分流 → update。

    状态前置校验落在「记录存在 + 判定未成立」两道：查无记录给定位线索，
    已判定异值给冲突拒绝——镜像 _scoped_row 的租户 miss 语义（他人租户行
    按 miss 处理，不确认存在性）。
    """
    row = session.get(TestRecords, record_id)
    if row is None or row.tenant_id != tenant_id:
        raise _reject(
            "VERDICT_RECORD_NOT_FOUND", f"检测记录不存在: {record_id}",
            hint="先用第 17 章查询工具确认记录主键（登记工具返回的 record.id）",
        )
    previous = row.verdict
    if previous is not None and previous != verdict:
        # 异值重复判定：温柔拒绝而非覆盖改判（工具层收紧，实码允许覆盖——
        # 边界差异在正文明示）。拒绝发生在任何写入之前，事务零副作用
        raise _reject(
            "VERDICT_CONFLICT",
            f"记录 {record_id} 已判定为 {previous}，与请求判定 {verdict} 冲突",
            hint="判定一经成立不允许覆盖改判；如需变更请走人工改判流程后重录",
            current_verdict=previous,
        )
    if previous == verdict:
        # 同值重复判定：幂等通过——零写入（updated_at 保持原值），调用方
        # 拿到与首次判定一致的记录体，重试不产生任何副作用
        return {
            "state": "VERDICT_ALREADY_SET",
            "record": _record_row(row),
            "note": "判定值与既有判定一致，幂等通过，未更新任何字段",
        }
    row.verdict = verdict
    row.updated_at = _now_iso()
    # 变更经 ORM 单元工作区，with 块正常退出即 commit——单行 UPDATE
    # 本身原子，事务边界在这里的意义是把「校验 + 写入」锁进同一把锁内
    return {"state": "VERDICT_SET", "record": _record_row(row)}


# （中略：__main__ 入口块略，stdio 运行入口与第 6 章同款）

@server.tool()
def set_record_verdict(
    record_id: str,
    verdict: str,
    tenant_id: str = DEFAULT_TENANT,
) -> dict[str, object]:
    """设置检测记录判定（真实库；E120 PATCH /api/test-records/{id}/verdict 语义）。

    幂等方向：记录未判定时设置成功（state=VERDICT_SET）；已判定同值重复设置
    幂等通过（state=VERDICT_ALREADY_SET，零写入）；已判定异值拒绝
    （VERDICT_CONFLICT，不覆盖改判）。

    Args:
        record_id: 检测记录主键（登记工具返回的 record.id）
        verdict: 判定值，pass（合格）或 fail（不合格）
        tenant_id: 租户（默认家族 dev 租户；真实部署应取自鉴权上下文）
    """
    if verdict not in VALID_VERDICTS:
        # 值域前置校验（工具层收紧）：脏判定值在入口拦下，不进事务
        raise _reject(
            "INVALID_ARGUMENT", f"verdict 取值非法: {verdict!r}",
            hint=f"判定值只认 {'/'.join(VALID_VERDICTS)}（家族码表 ReceiptResult）",
        )
    try:
        with SessionLocal() as session, session.begin():
            outcome = _verdict_in_tx(session, record_id, verdict, tenant_id)
    except OperationalError as exc:
        raise _db_guard(exc, "连接") from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "写入") from exc
    return outcome