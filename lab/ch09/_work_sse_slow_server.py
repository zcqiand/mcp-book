"""SSE 延迟提交窗口实测：慢工具变体 server + 探针（临时验证件，非书稿代码清单）。

目的：拿 text/event-stream 提交的报文层直接证据。
实锚（mcp/server/_streamable_http_modern.py）：json_response=False 时，
handler 在 _SSE_PING_INTERVAL=15.0s 窗口内完成且未发通知 → application/json；
超过窗口 → 提交 text/event-stream，先以 : ping 注释行保活，handler 出结果
后以 event: message 帧收束。本变体 server 只加一个 sleep(18) 的慢工具，
其余与 server_http.py 相同，端口 8211，跑完即停，不入书。

运行方式（在 mcp-book 仓根，另开终端）：
    .venv/Scripts/python.exe lab/ch09/_work_sse_slow_server.py   # 终端 1
    .venv/Scripts/python.exe lab/ch09/_work_sse_slow_probe.py    # 终端 2
"""

import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from mcp.server import MCPServer

server = MCPServer(name="sse-slow-probe")


@server.tool()
def slow_probe(seconds: int = 18) -> str:
    """休眠指定秒数后返回完成标记（SSE 提交窗口实测专用）。"""
    time.sleep(seconds)
    return f"slow-done-{seconds}s"


if __name__ == "__main__":
    # 端口 8211 与主验证件(8210)分离，互不干扰；json_response 保持默认 False
    server.run(transport="streamable-http", host="127.0.0.1", port=8211)
