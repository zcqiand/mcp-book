"""第 9 章连通验证脚本：对 Streamable HTTP 版 server 做工具面全检（非书稿代码清单）。

验证对象：lab/ch09/server_http.py 启动的 HTTP 端点（默认 http://127.0.0.1:8210/mcp）。
验证内容三段：
- ① 端口等待：server 启动需数秒（uvicorn 装配），先轮询端口就绪再发请求，
  避免脚本先于服务启动而误报连接拒绝；
- ② 裸探针三发：用 httpx2 直接 POST，不经 SDK client 包装——这一层能看到
  SDK 包装之下不可见的 Content-Type 与报文原貌，是 SSE 流式通道的直接
  证据来源。三发对应 mcp 2.3.0 modern 路由的校验阶梯与 spec 2026-07-28
  的两个结构性变化（mcp/shared/inbound.py「validation ladder」实锚）：
  第一发 initialize + params 平铺旧形态——信封缺失，-32602 拒；
  第二发 initialize + _meta 信封齐备——-32020 拒缺 Mcp-Method 头，
  补齐后仍 -32601 Method not found：spec 2026-07-28 已移除 initialize
  握手方法本身，每条请求自带 params._meta 信封（协议版本+客户端能力），
  无握手阶段；
  第三发 tools/list + _meta 信封 + Mcp-Method 头——200，响应体为
  text/event-stream 事件流（SSE 流式通道的报文层证据）。
- ③ SDK client 全链：mcp.Client 传 URL 字符串即走 streamable_http_client
  传输（client.py 第 291 行 docstring 实锚），依次 tools/list、
  tools/call list_labs、tools/call get_test_records（含一发故意失败），
  打印 result 形态。

运行方式（在 mcp-book 仓根，先启动 server_http.py）：
    .venv/Scripts/python.exe lab/ch09/connect_check.py
退出码 0=全部通过，1=任一断言失败（可挂回归检查）。
"""

import asyncio
import json
import socket
import sys
import time

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import httpx2
from mcp import Client

SERVER_URL = "http://127.0.0.1:8210/mcp"
HOST, PORT = "127.0.0.1", 8210

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"


def wait_for_port(timeout_seconds: float = 30.0) -> None:
    """轮询 TCP 端口直到可连，超时报错退出——把「服务未就绪」与「协议失败」分开。"""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if probe.connect_ex((HOST, PORT)) == 0:
                print(f"PORT> {HOST}:{PORT} 就绪")
                return
        time.sleep(0.5)
    raise SystemExit(f"FAIL> 端口 {PORT} 在 {timeout_seconds}s 内未就绪，server 未启动或端口不符")


def post_raw(label: str, method: str, params: dict, method_header: str | None = None) -> None:
    """发一发裸 JSON-RPC 请求并打印 HTTP 层原貌（状态码/头/响应体）。

    Accept 头必须同时带 application/json 与 text/event-stream：
    Streamable HTTP 规范要求客户端声明双接受类型。
    method_header 补 Mcp-Method 头（2.3.0 要求头值与报文 method 一致），
    None 则不发——用于实测「缺头被拒」这一级校验。
    读响应体必须带超时：json_response=False 时响应体是 SSE 事件流，
    若 server 端流不闭合，无超时的读会把脚本挂死。
    """
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
    }
    if method_header is not None:
        headers["MCP-Method"] = method_header
    with httpx2.Client(timeout=10.0) as http:
        response = http.post(SERVER_URL, json=request, headers=headers)
        print(f"{label}> 状态码:", response.status_code)
        print(f"{label}> Content-Type:", response.headers.get("content-type"))
        print(f"{label}> mcp-session-id:", response.headers.get("mcp-session-id"))
        print(f"{label}> 响应体原文:")
        print(response.text)


# params._meta 信封：spec 2026-07-28 起每条请求自带协议版本与客户端能力
# （键名 io.modelcontextprotocol/protocolVersion、io.modelcontextprotocol/clientCapabilities）
ENVELOPE_META = {
    "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
    "_meta": {
        "io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION,
        "io.modelcontextprotocol/clientCapabilities": {},
    },
}


def raw_probe_sequence() -> None:
    """裸探针三发：握手移除 + per-request 信封 + SSE 流式通道逐级实测。"""
    print("--- PROBE-A initialize + params 平铺旧形态（spec 2025-11-25 前口径）---")
    post_raw("PROBE-A", "initialize", {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
    })
    print("--- PROBE-B initialize + _meta 信封 + Mcp-Method 头（形态齐备）---")
    post_raw("PROBE-B", "initialize", ENVELOPE_META, method_header="initialize")
    print("--- PROBE-C tools/list + _meta 信封 + Mcp-Method 头（无握手直呼）---")
    post_raw("PROBE-C", "tools/list", ENVELOPE_META, method_header="tools/list")


async def sdk_client_checks() -> None:
    """SDK client 全链：tools/list 与三次 tools/call，打印 result 形态。"""
    # Client 接受 URL 字符串即按 Streamable HTTP 连入，无须手工构造信封；
    # 与第 8 章 stdio 捕获序列同序：先 tools/list 后 tools/call
    async with Client(SERVER_URL) as client:
        tools = await client.list_tools()
        print("SDK> tools/list 共", len(tools.tools), "个工具")
        for tool in tools.tools:
            print("SDK> TOOL>", tool.name)

        labs_result = await client.call_tool("list_labs", {})
        print("SDK> tools/call list_labs ->")
        print("SDK> isError:", labs_result.is_error)
        print("SDK> structuredContent:", json.dumps(labs_result.structured_content, ensure_ascii=False))
        print("SDK> content[0].text 首 60 字:", labs_result.content[0].text[:60])

        records_result = await client.call_tool(
            "get_test_records", {"lab_name": "检测一室", "limit": 2}
        )
        print("SDK> tools/call get_test_records(检测一室, limit=2) ->")
        print("SDK> isError:", records_result.is_error)
        print("SDK> structuredContent:", json.dumps(records_result.structured_content, ensure_ascii=False))

        # 失败分支也要验：未知实验室名应走工具层错误（isError=true），
        # 与第 8 章「工具层错误走 isError、协议层错误走 error 信封」口径对表
        bad_result = await client.call_tool("get_test_records", {"lab_name": "不存在的实验室"})
        print("SDK> tools/call get_test_records(未知实验室) -> isError:", bad_result.is_error)
        print("SDK> content[0].text:", bad_result.content[0].text[:80])

        assert labs_result.is_error is False
        assert len(labs_result.structured_content["result"]) == 3
        assert records_result.is_error is False
        assert len(records_result.structured_content["result"]) == 2
        assert bad_result.is_error is True
        print("PASS> tools/list + 3 次 tools/call 全部通过")


async def main() -> None:
    wait_for_port()
    print("=== ① 裸探针三发（HTTP 层原貌）===")
    raw_probe_sequence()
    print("=== ② SDK client 全链（tools/list + tools/call）===")
    await sdk_client_checks()


if __name__ == "__main__":
    asyncio.run(main())
