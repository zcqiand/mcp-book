"""SSE 流式通道直接证据探针（非书稿代码清单，临时验证件）。

实锚（mcp/server/_streamable_http_modern.py，mcp==2.3.0 实测）：
- modern 路由下 POST 是自包含单次交换：无 initialize 握手、无 Mcp-Session-Id；
- json_response=False（server_http.py 未改默认）时响应默认走 SSE 路径，
  但「延迟提交」：handler 在 _SSE_PING_INTERVAL=15.0s 窗口内完成且未发
  通知 → 仍回 application/json（connect_check.py PROBE-C 即此形态）；
- 例外：subscriptions/listen 的响应是通知流，「never JSON」——无论
  json_response 取值，必走 SSE 路径（模块 docstring 与两处 carve-out 实锚）。

本探针 POST 一发 subscriptions/listen（Accept 声明双类型），流式读响应：
先取状态码与 Content-Type 头，再读首个数据块（应为 SSE event: message
帧或 : ping 注释行），读一块即断——目的只是拿到「text/event-stream
已提交」的报文层证据，不消费完整订阅流。

运行方式（在 mcp-book 仓根，先启动 server_http.py）：
    .venv/Scripts/python.exe lab/ch09/_work_sse_probe.py
"""

import json
import socket
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import httpx2

SERVER_URL = "http://127.0.0.1:8210/mcp"
PROTOCOL_VERSION = "2026-07-28"


def wait_for_port(timeout_seconds: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if probe.connect_ex(("127.0.0.1", 8210)) == 0:
                print(f"PORT> 127.0.0.1:8210 就绪")
                return
        time.sleep(0.5)
    raise SystemExit("FAIL> 端口未就绪")


def main() -> None:
    wait_for_port()
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "subscriptions/listen",
        "params": {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION,
                "io.modelcontextprotocol/clientCapabilities": {},
            },
        },
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": "subscriptions/listen",
    }
    # 流式读：SSE 提交后 server 会以 : ping 注释行保活，流不闭合，
    # 整体 .text 读会挂死——逐块读一块即停
    with httpx2.Client(timeout=30.0) as http:
        with http.stream("POST", SERVER_URL, json=request, headers=headers) as response:
            print("SSE> 状态码:", response.status_code)
            print("SSE> Content-Type:", response.headers.get("content-type"))
            print("SSE> 首块原文:")
            for chunk in response.iter_bytes():
                print(chunk.decode("utf-8", errors="replace"))
                break
    print("PASS> SSE 探针完成")


if __name__ == "__main__":
    main()
