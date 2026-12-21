"""慢工具 SSE 探针（临时验证件）：对 8211 端口 tools/call slow_probe，
流式读响应头与首块，验证超过 15s 延迟窗口后 text/event-stream 的提交。

运行方式（在 mcp-book 仓根，先启动 _work_sse_slow_server.py）：
    .venv/Scripts/python.exe lab/ch09/_work_sse_slow_probe.py
"""

import socket
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import httpx2

PROTOCOL_VERSION = "2026-07-28"


def wait_for_port(port: int, timeout_seconds: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                print(f"PORT> 127.0.0.1:{port} 就绪")
                return
        time.sleep(0.5)
    raise SystemExit(f"FAIL> 端口 {port} 未就绪")


def main() -> None:
    wait_for_port(8211)
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "slow_probe",
            "arguments": {"seconds": 18},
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
        "MCP-Method": "tools/call",
        "MCP-Name": "slow_probe",
    }
    started = time.monotonic()
    with httpx2.Client(timeout=60.0) as http:
        with http.stream("POST", "http://127.0.0.1:8211/mcp", json=request, headers=headers) as response:
            elapsed = time.monotonic() - started
            print(f"SSE-PROBE> 发出请求至响应头到达耗时: {elapsed:.1f}s")
            print("SSE-PROBE> 状态码:", response.status_code)
            print("SSE-PROBE> Content-Type:", response.headers.get("content-type"))
            print("SSE-PROBE> 响应体首 3 块:")
            for index, chunk in enumerate(response.iter_bytes()):
                print(f"SSE-PROBE> chunk[{index}]:")
                print(chunk.decode("utf-8", errors="replace"))
                if index >= 2:
                    break
    print("PASS> 慢工具 SSE 探针完成")


if __name__ == "__main__":
    main()
