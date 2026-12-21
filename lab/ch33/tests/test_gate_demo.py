"""ch33 门禁演示模块的测试（pytest 最小面，零第三方依赖）。

6 个用例覆盖：错误负载形状（带 id / 通知缺 id）、越界 code 拒绝、
id 规范化（数字串→int / 文本串原样 / 空串拒绝）。
"""
from __future__ import annotations

import pytest

from gate_demo import jsonrpc_error, normalize_request_id


def test_jsonrpc_error_shape_with_id() -> None:
    payload = jsonrpc_error(-32601, "Method not found", 7)
    assert payload == {
        "jsonrpc": "2.0",
        "error": {"code": -32601, "message": "Method not found"},
        "id": 7,
    }


def test_jsonrpc_error_notification_has_no_id() -> None:
    payload = jsonrpc_error(-32700, "Parse error")
    assert payload["error"]["code"] == -32700
    assert "id" not in payload


def test_jsonrpc_error_rejects_out_of_range_code() -> None:
    with pytest.raises(ValueError):
        jsonrpc_error(-100, "not in reserved range")
    with pytest.raises(ValueError):
        jsonrpc_error(0, "zero is not an error code")


def test_normalize_request_id_numeric_becomes_int() -> None:
    normalized = normalize_request_id("42")
    assert normalized == 42
    assert isinstance(normalized, int)


def test_normalize_request_id_textual_stays_str() -> None:
    assert normalize_request_id("req-1") == "req-1"


def test_normalize_request_id_empty_rejected() -> None:
    with pytest.raises(ValueError):
        normalize_request_id("")
