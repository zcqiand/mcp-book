# strict 模式的模块级标记：本文件全部用例跑在 pytest-asyncio 事件循环里
pytestmark = pytest.mark.asyncio

async def call_tool(name: str, args: dict) -> dict:
    """正常路径封装：非 isError 才算通过，返回解析后的业务负载。"""
    result = await q.server.call_tool(name, args)
    assert not result.is_error, result.content[0].text
    return json.loads(result.content[0].text)

# （中略：其余用例见后段）

# ---- 错误三态 ----

async def test_get_sample_unknown_id_is_sample_not_found() -> None:
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("get_sample", {"sample_id": "S-NO-SUCH"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "SAMPLE_NOT_FOUND"
    # 码表对拍：retryable 状态位两侧必须一致（ch20 码表回归护栏）
    assert payload["retryable"] == codes.get_entry("SAMPLE_NOT_FOUND")["retryable"]

# （中略：他人租户行按 miss 处理 1 例、空白串拦截 1 例与分页值域拦截 2 例）

async def test_get_sample_db_unavailable_is_retryable_error(monkeypatch) -> None:
    # 环境故障态：连接拒绝 → OperationalError → _db_guard → DB_UNAVAILABLE。
    # 故意失败作为测试手段（ch12 定义/ch20 划界）：失败面被精确圈定在
    # monkeypatch 的死连接上，库本身零触碰
    dead = q.build_session_factory(
        "postgresql://postgres:postgres@127.0.0.1:54999/lab_ch21_verify"
    )
    monkeypatch.setattr(q, "SessionLocal", dead)
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("get_sample", {"sample_id": "S-2026-0101-01"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "DB_UNAVAILABLE"
    # 可重试态是 DB_UNAVAILABLE 的语义核心：模型该重试而不是改参数
    assert payload["retryable"] is True
    assert payload["retryable"] == codes.get_entry("DB_UNAVAILABLE")["retryable"]

# （中略：list_samples 同款死连接用例 1 例）