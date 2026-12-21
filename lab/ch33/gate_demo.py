"""ch33 CI 门禁守护的演示模块（第 33 章示例）。

功能刻意保持最小：JSON-RPC 2.0 错误负载构造器 + 请求 id 规范化。
它的职责不是业务，而是给 ruff / mypy / pytest 三道门禁提供
可被真实检查、也可被真实打破的对象（红灯→绿灯宿主侧实测见
output/xr-know-027/_work/receipts/ch33-ci-receipt.txt）。

运行环境：零第三方依赖，纯标准库（Python >= 3.10 语法口径）。
"""
from __future__ import annotations

# JSON-RPC 2.0 spec：-32768 到 -32000 为预定义错误保留区间
RESERVED_CODE_MIN = -32768
RESERVED_CODE_MAX = -32000


def jsonrpc_error(code: int, message: str, id_value: int | str | None = None) -> dict:
    """构造 JSON-RPC 2.0 error 响应对象。

    code 必须落在 -32768..-32000 的保留区间；id_value 与请求 id 对应，
    通知请求（无 id）传 None 或缺省。越界 code 抛 ValueError——客户端
    收到越界 code 无法归类处理，构造期就该拦下。
    """
    if not RESERVED_CODE_MIN <= code <= RESERVED_CODE_MAX:
        raise ValueError(f"code out of reserved range -32768..-32000: {code}")
    payload: dict = {"jsonrpc": "2.0", "error": {"code": code, "message": message}}
    if id_value is not None:
        payload["id"] = id_value
    return payload


def normalize_request_id(raw: str) -> int | str:
    """把外部输入的 id 字符串规范化为 JSON-RPC 合法 id 类型。

    纯数字串 → int（协议 id 的数值形态）；其余原样以 str 返回。
    空串无法构成合法 id，抛 ValueError。
    """
    if raw == "":
        raise ValueError("empty id")
    if raw.isdigit():
        return int(raw)
    return raw
