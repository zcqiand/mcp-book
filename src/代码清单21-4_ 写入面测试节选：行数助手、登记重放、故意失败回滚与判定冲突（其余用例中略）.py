# 本套测试写入行的统一前缀：clean_write_state teardown 按前缀清场（conftest）
_NEW_PREFIX = "TR-CH21-"

# （中略：call_tool 封装与 _register_args 标准载荷构造，同清单 21-3 形态）

def _count(engine, where: str = "1=1", **params: object) -> int:
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM test_records WHERE {where}"), params).scalar_one()

def _row(engine, record_id: str) -> dict:
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT verdict, updated_at FROM test_records WHERE id = :rid"),
            {"rid": record_id},
        )
        row = result.mappings().first()
        return dict(row) if row is not None else {}

async def test_register_created_then_replay_folds(clean_write_state) -> None:
    engine = clean_write_state
    before = _count(engine)
    first = await call_tool("register_test_record", _register_args(f"{_NEW_PREFIX}0001"))
    # CREATED：新行真实落库（独立计数，不信工具自述）
    assert first["state"] == "CREATED"
    assert first["record"]["id"] == f"{_NEW_PREFIX}0001"
    assert _count(engine) == before + 1
    # 重放同键同载荷：温柔拒绝而非报错崩面，返回既有记录且零新增行
    replay = await call_tool("register_test_record", _register_args(f"{_NEW_PREFIX}0001"))
    assert replay["state"] == "IDEMPOTENT_REPLAY"
    assert replay["record"]["id"] == first["record"]["id"]
    assert replay["record"]["created_at"] == first["record"]["created_at"]
    assert _count(engine) == before + 1  # 重放零写入

# （中略：登记面同键不同载荷撞车 RECORD_ID_TAKEN 1 例）

async def test_register_constraint_rejected_rolls_back(clean_write_state) -> None:
    engine = clean_write_state
    before = _count(engine)
    # 字典外 parameter_code：外键违约在事务内 flush 显形 → with 块回滚
    with pytest.raises(ToolError) as ei:
        await call_tool("register_test_record", _register_args(f"{_NEW_PREFIX}0003", parameter_code="PM-GHOST"))
    payload = payload_of(ei.value)
    assert payload["error_code"] == "CONSTRAINT_REJECTED"
    assert payload["retryable"] == codes.get_entry("CONSTRAINT_REJECTED")["retryable"]
    # 整体回滚的硬证据：行数原样，连半截数据都没有
    assert _count(engine) == before
    assert _count(engine, "id = :rid", rid=f"{_NEW_PREFIX}0003") == 0

# （中略：登记面必填空白与幻觉判定值两例 INVALID_ARGUMENT 入口拦截；判定三分流之 VERDICT_SET 置值成功与 VERDICT_ALREADY_SET 零写入 2 例）

async def test_verdict_conflict_refuses_overwrite(clean_write_state) -> None:
    engine = clean_write_state
    # 已判定异值重复设置：温柔拒绝不覆盖改判（工具层收紧，实码允许覆盖）
    with pytest.raises(ToolError) as ei:
        await call_tool("set_record_verdict", {"record_id": "TR-SEED-0001", "verdict": "fail"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "VERDICT_CONFLICT"
    assert payload["retryable"] == codes.get_entry("VERDICT_CONFLICT")["retryable"]
    assert payload["current_verdict"] == "pass"
    # 拒绝发生在任何写入之前：库内判定原样（改判只能走人工流程）
    assert _row(engine, "TR-SEED-0001")["verdict"] == "pass"

# （中略：判定路径查无记录 VERDICT_RECORD_NOT_FOUND 与脏判定值 INVALID_ARGUMENT 2 例）