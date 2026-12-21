"""ch17 查询工具面测试（第 21 章示例）：list_samples / get_sample 正例 +
错误三态（SAMPLE_NOT_FOUND / INVALID_ARGUMENT / DB_UNAVAILABLE）。

测试入口选 await server.call_tool(...) 而不是直接调装饰后的原函数：
call_tool 走的是真实注册面（schema 绑定 → 工具分发 → 结果封装），直接调
Python 函数绕过了 MCP 层，测到的就不是「工具」而是普通函数——异步工具层
的回归价值在协议分发面，这正是 pytest-asyncio（1.5.0，strict 标记式）
进场的理由。

错误断言承 ch20 码表（error_codes.CODE_TABLE）：每发错误负载除断言
error_code 本尊外，还对拍 retryable 状态位——码表与工具体任何一侧漂移
（改了 retryable 忘了另一侧）当场红，这就是「按码分支」前提的回归护栏。

DB_UNAVAILABLE 用 monkeypatch 把工具模块的 SessionLocal 换成指向
127.0.0.1:54999（本机未开端口，连接拒绝）的工厂：不制造真实宕库，
隔离确定且可重复——故意失败在这里是测试手段（承 ch12 定义、ch20 划界句）。

运行方式（mcp-book 仓根）：python -X utf8 -m pytest lab/ch21 -v（虚拟环境需 mcp==2.3.0、fastapi、sqlalchemy、pytest==9.1.1、pytest-asyncio==1.5.0；家族实体模块 import 链要 fastapi）
实测回执：output/xr-know-027/_work/receipts/ch21-pytest-run.txt
"""

from __future__ import annotations

import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

import error_codes as codes
import tools_sample_query as q

from conftest import payload_of

# strict 模式的模块级标记：本文件全部用例跑在 pytest-asyncio 事件循环里
pytestmark = pytest.mark.asyncio


async def call_tool(name: str, args: dict) -> dict:
    """正常路径封装：非 isError 才算通过，返回解析后的业务负载。"""
    result = await q.server.call_tool(name, args)
    assert not result.is_error, result.content[0].text
    return json.loads(result.content[0].text)


# ---- list_samples 正例 ----


async def test_list_samples_returns_all_seeded(verify_db) -> None:
    data = await call_tool("list_samples", {})
    # 种子八件全量可见：total 与 items 双断言，防「只回显分页不切片」回归
    assert data["total"] == 8
    assert data["page"] == 1 and data["page_size"] == 20
    assert len(data["items"]) == 8
    # 行形状：业务字段 snake_case（双轨口径），主键/编号/名称三键必在
    row = data["items"][0]
    for key in ("id", "sample_code", "sample_name", "grade", "receipt_id"):
        assert key in row, key


async def test_list_samples_keyword_matches_code_or_name() -> None:
    # 关键字命中名称（钢筋试件 ×2）
    by_name = await call_tool("list_samples", {"keyword": "钢筋试件"})
    assert by_name["total"] == 2
    assert {r["id"] for r in by_name["items"]} == {"S-2026-0103-01", "S-2026-0103-02"}
    # 关键字命中编号（lower contains：小写前缀照样命中大写编号 ×3）
    by_code = await call_tool("list_samples", {"keyword": "yp-2026-0101"})
    assert by_code["total"] == 3


async def test_list_samples_pagination_slices_in_sql_order() -> None:
    data = await call_tool("list_samples", {"page": 2, "page_size": 3})
    assert data["total"] == 8 and len(data["items"]) == 3
    # 排序键与 impl 逐字对齐（created_at DESC, sample_code）：
    # 全量序为 0104-01 → 0103-02 → 0103-01 → 0102-02 → 0102-01 → 0101-03 → …
    # 第 2 页（每页 3 条）切出第 4-6 位——SQL 层真切片的顺序断言
    assert [r["id"] for r in data["items"]] == [
        "S-2026-0102-02", "S-2026-0102-01", "S-2026-0101-03",
    ]


async def test_list_samples_filters_by_receipt_id() -> None:
    data = await call_tool("list_samples", {"receipt_id": "HR-2026-0102"})
    assert data["total"] == 2
    assert {r["id"] for r in data["items"]} == {"S-2026-0102-01", "S-2026-0102-02"}


async def test_list_samples_other_tenant_is_empty_not_error() -> None:
    # 列表面的租户过滤是过滤不是拒绝：他人租户返回空集而非错误
    data = await call_tool("list_samples", {"tenant_id": "TENANT-999"})
    assert data["total"] == 0 and data["items"] == []


# ---- get_sample 正例（含 relationship 链）----


async def test_get_sample_returns_row_with_receipt_join() -> None:
    data = await call_tool("get_sample", {"sample_id": "S-2026-0101-01"})
    assert data["id"] == "S-2026-0101-01"
    assert data["sample_code"] == "YP-2026-0101-01"
    # 复用实码 relationship 拿委托单面：join 断言锁定「不写第二套 JOIN」的承诺
    assert data["receipt"] is not None
    assert data["receipt"]["commission_code"] == "WT-2026-0101"
    assert data["receipt"]["flow_status"] == "issuance"
    assert data["receipt"]["category_code"] == "RN-01"

# ---- 错误三态 ----


async def test_get_sample_unknown_id_is_sample_not_found() -> None:
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("get_sample", {"sample_id": "S-NO-SUCH"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "SAMPLE_NOT_FOUND"
    # 码表对拍：retryable 状态位两侧必须一致（ch20 码表回归护栏）
    assert payload["retryable"] == codes.get_entry("SAMPLE_NOT_FOUND")["retryable"]


async def test_get_sample_cross_tenant_row_is_miss_not_leak() -> None:
    # 隔离语义：他人租户行按 miss 处理，不向外确认「存在但不属于你」
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("get_sample", {"sample_id": "S-2026-0101-01", "tenant_id": "TENANT-999"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "SAMPLE_NOT_FOUND"


async def test_get_sample_blank_id_is_invalid_argument() -> None:
    # 空白串在 schema 层是合法 str：值域规则靠工具体自查拦截
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("get_sample", {"sample_id": "   "})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "INVALID_ARGUMENT"
    assert payload["retryable"] == codes.get_entry("INVALID_ARGUMENT")["retryable"]


async def test_list_samples_page_below_one_is_invalid_argument() -> None:
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("list_samples", {"page": 0})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "INVALID_ARGUMENT"
    assert "page" in payload["message"]


async def test_list_samples_page_size_over_limit_is_invalid_argument() -> None:
    # 上限 50（工具层收紧防上下文撑爆）：51 必拒，且 hint 给分页线索
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("list_samples", {"page_size": 51})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "INVALID_ARGUMENT"
    assert "page" in payload["hint"].lower()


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


async def test_list_samples_db_unavailable_is_retryable_error(monkeypatch) -> None:
    # 读面第二入口同款三态基座：两工具共享 _db_guard，任一漂移都该红
    dead = q.build_session_factory(
        "postgresql://postgres:postgres@127.0.0.1:54999/lab_ch21_verify"
    )
    monkeypatch.setattr(q, "SessionLocal", dead)
    with pytest.raises(ToolError) as ei:
        await q.server.call_tool("list_samples", {"page": 1, "page_size": 5})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "DB_UNAVAILABLE"
    assert payload["retryable"] is True
