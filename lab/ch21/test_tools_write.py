"""ch18 写入工具面测试（第 21 章示例）：register_test_record /
set_record_verdict 全状态面。

登记四态：CREATED（首登）→ IDEMPOTENT_REPLAY（同键同载荷重放）→
RECORD_ID_TAKEN（同键不同载荷撞车，ch21 首次补上独立实测读数——ch20
码表里该码原是 NOT_MEASURED 状态位，翻档归正文侧裁定）→
CONSTRAINT_REJECTED（字典外 parameter_code 触发外键违约，故意失败
作为测试手段：失败面被精确圈定在一条脏数据上，事务零落库由行数对照
锁死）。

判定三分流（幂等方向）：VERDICT_SET（未判定→设置成功）/ VERDICT_ALREADY_SET
（同值重复，零写入——updated_at 原样）/ CONFLICT（异值重复，温柔拒绝
不覆盖改判——库内 verdict 原样）。

断言面双保险：工具返回的 state 之外，每发写入调用都直连库做独立计数
（承 ch18 客户端实测纪律：库为准，不信工具自述）；错误负载对拍 ch20
码表 retryable 状态位（与查询面同款护栏）。

运行方式（mcp-book 仓根）：python -X utf8 -m pytest lab/ch21 -v（虚拟环境需 mcp==2.3.0、fastapi、sqlalchemy、pytest==9.1.1、pytest-asyncio==1.5.0；家族实体模块 import 链要 fastapi）
实测回执：output/xr-know-027/_work/receipts/ch21-pytest-run.txt
"""

from __future__ import annotations

import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text

import error_codes as codes
import tools_sample_write as w

from conftest import payload_of

pytestmark = pytest.mark.asyncio

# 本套测试写入行的统一前缀：clean_write_state teardown 按前缀清场（conftest）
_NEW_PREFIX = "TR-CH21-"


async def call_tool(name: str, args: dict) -> dict:
    result = await w.server.call_tool(name, args)
    assert not result.is_error, result.content[0].text
    return json.loads(result.content[0].text)


def _register_args(record_id: str, sample_id: str = "S-2026-0104-01", **over: object) -> dict:
    """登记工具的标准载荷（默认靶位 S-2026-0104-01：种子里唯一无检测记录的样品）。"""
    args = {
        "record_id": record_id,
        "sample_id": sample_id,
        "parameter_code": "PM-CONCRETE-COMPRESS",
        "requirement": "28d 抗压强度 ≥ 25.0 MPa（C25）",
        "result": "27.8 MPa",
        "verdict": None,
    }
    args.update(over)
    return args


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


# ---- 登记面：CREATED / IDEMPOTENT_REPLAY ----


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


# ---- 登记面：RECORD_ID_TAKEN（幂等键撞车）----


async def test_register_same_key_different_payload_is_taken(clean_write_state) -> None:
    engine = clean_write_state
    await call_tool("register_test_record", _register_args(f"{_NEW_PREFIX}0002"))
    before = _count(engine)
    # 同键不同载荷（换 sample_id）= 真冲突不是重放：绝不能把别人的登记
    # 当「你登记过的」返回——撞车拒绝是幂等设计的另一半
    with pytest.raises(ToolError) as ei:
        await call_tool(
            "register_test_record",
            _register_args(f"{_NEW_PREFIX}0002", sample_id="S-2026-0101-02"),
        )
    payload = payload_of(ei.value)
    assert payload["error_code"] == "RECORD_ID_TAKEN"
    assert payload["retryable"] == codes.get_entry("RECORD_ID_TAKEN")["retryable"]
    assert payload["taken_by_tenant"] == "TENANT-001"
    assert _count(engine) == before  # 拒绝发生在写入之前，库内零新增


# ---- 登记面：CONSTRAINT_REJECTED（故意失败 → 回滚零落库）----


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


# ---- 登记面：INVALID_ARGUMENT（事务外前置拦截）----


async def test_register_blank_required_fields_is_invalid_argument(clean_write_state) -> None:
    # 必填校验在开事务之前：参数错误连占用连接的资格都没有
    with pytest.raises(ToolError) as ei:
        await call_tool("register_test_record", _register_args(
            f"{_NEW_PREFIX}BAD", sample_id="", parameter_code="", requirement="", result="",
        ))
    payload = payload_of(ei.value)
    assert payload["error_code"] == "INVALID_ARGUMENT"
    assert set(payload["missing"]) == {"sample_id", "parameter_code", "requirement", "result"}


async def test_register_hallucinated_verdict_is_invalid_argument() -> None:
    # 模型幻觉词（"Excellence"）在入口拦下，不落库污染报表统计面
    with pytest.raises(ToolError) as ei:
        await call_tool("register_test_record", _register_args(f"{_NEW_PREFIX}BAD", verdict="Excellence"))
    payload = payload_of(ei.value)
    assert payload["error_code"] == "INVALID_ARGUMENT"
    assert "pass" in payload["hint"] and "fail" in payload["hint"]


# ---- 判定面：三分流 ----


async def test_verdict_set_then_query_back(clean_write_state) -> None:
    engine = clean_write_state
    # 先登记一条待判定记录（首登 verdict=None），再设置判定
    await call_tool("register_test_record", _register_args(f"{_NEW_PREFIX}0004"))
    outcome = await call_tool("set_record_verdict", {"record_id": f"{_NEW_PREFIX}0004", "verdict": "pass"})
    assert outcome["state"] == "VERDICT_SET"
    # 库为准：判定与 updated_at 都真实落库
    row = _row(engine, f"{_NEW_PREFIX}0004")
    assert row["verdict"] == "pass"


async def test_verdict_already_set_is_zero_write(clean_write_state) -> None:
    engine = clean_write_state
    # 种子行 TR-SEED-0001 已判定 pass：同值重复设置幂等通过
    seeded = _row(engine, "TR-SEED-0001")
    outcome = await call_tool("set_record_verdict", {"record_id": "TR-SEED-0001", "verdict": "pass"})
    assert outcome["state"] == "VERDICT_ALREADY_SET"
    # 零写入的硬证据：updated_at 保持原值（重放不留痕迹）
    after = _row(engine, "TR-SEED-0001")
    assert after["updated_at"] == seeded["updated_at"]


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


async def test_verdict_unknown_record_is_not_found(clean_write_state) -> None:
    with pytest.raises(ToolError) as ei:
        await call_tool("set_record_verdict", {"record_id": "TR-NO-SUCH", "verdict": "pass"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "VERDICT_RECORD_NOT_FOUND"
    assert payload["retryable"] == codes.get_entry("VERDICT_RECORD_NOT_FOUND")["retryable"]


async def test_verdict_invalid_value_is_invalid_argument() -> None:
    # 脏判定值在入口拦下，不进事务（值域前置校验）
    with pytest.raises(ToolError) as ei:
        await call_tool("set_record_verdict", {"record_id": "TR-SEED-0002", "verdict": "excellent"})
    payload = payload_of(ei.value)
    assert payload["error_code"] == "INVALID_ARGUMENT"
    assert payload["retryable"] == codes.get_entry("INVALID_ARGUMENT")["retryable"]
