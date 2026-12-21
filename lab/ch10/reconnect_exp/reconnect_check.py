"""第 10 章断线重连实验：连接中断 → 重连 → 状态恢复最小实验（实验主件）。

实验设计（两轨对照，全程 HTTP 层读数）：
- STAGE-1 现行口径（spec 2026-07-28）：RAW-MODERN 裸探针 + SDK client
  两次连接。首次连接发起调用后断开，二次重连不经任何握手步骤、
  直呼 tools/list 与 tools/call——若成功，说明 modern 路由下每条
  请求自足，断线没有需要恢复的连接态。
- STAGE-2 legacy 兼容路径（spec 2025-11-25 revision 对照，全程
  标注 revision 号）：握手期版本头的流量进入 SDK 传输层会话管理器，
  实测四步——签发 mcp-session-id；新 TCP 连接凭同一 id 续用状态
  （重连即续用）；空闲超时后旧 id 404（服务端已回收）；显式
  DELETE 终止后同 id 404。
- STAGE-3 受控关停并回收 server 侧日志：会话开设/超时回收/终止
  三类日志行与客户端读数互证。

运行方式（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch10/reconnect_exp/reconnect_check.py
退出码 0=全部阶段通过，1=任一断言失败（可挂回归检查）。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）；httpx2（SDK 硬依赖）
实测回执：output/xr-know-027/_work/receipts/ch10-reconnect-run.txt
（一次完整实验的命令+结果逐字留档）
"""

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import httpx2
from mcp import Client

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
HOST, PORT = "127.0.0.1", 8211
SERVER_URL = f"http://{HOST}:{PORT}/mcp"
IDLE_TIMEOUT = 6.0  # 与 server.py 默认值一致；等待回收用 IDLE_TIMEOUT + 2 秒

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# params._meta 信封：spec 2026-07-28 起每条请求自带协议版本与客户端能力
# （键名 io.modelcontextprotocol/protocolVersion、io.modelcontextprotocol/clientCapabilities）
ENVELOPE_META = {
    "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
    "_meta": {
        "io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION,
        "io.modelcontextprotocol/clientCapabilities": {},
    },
}


def wait_for_port(target: bool, timeout_seconds: float = 30.0) -> bool:
    """轮询 TCP 端口到期望状态；本脚本与 server 分属进程，阻塞轮询安全。"""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((HOST, PORT)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def raw_probe(label: str, method: str, params: dict, method_header: str | None = None,
              session_id: str | None = None, version_header: str | None = PROTOCOL_VERSION) -> httpx2.Response:
    """发一发裸 JSON-RPC 请求并打印 HTTP 层原貌（状态码/头/响应体节选）。

    version_header 缺省带 2026-07-28（modern 路由）；置 None 表示
    不带版本头——实测口径：无版本头的流量进入握手期兼容路径。
    读响应体必须带超时：兼容路径的响应是 SSE 事件流，无超时的读
    在流不闭合时会把脚本挂死。
    """
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if version_header is not None:
        headers["MCP-Protocol-Version"] = version_header
    if method_header is not None:
        headers["MCP-Method"] = method_header
    if session_id is not None:
        headers["mcp-session-id"] = session_id
    with httpx2.Client(timeout=10.0) as http:
        response = http.post(SERVER_URL, json=request, headers=headers)
        sid = response.headers.get("mcp-session-id")
        print(f"{label}> 状态码:", response.status_code)
        print(f"{label}> Content-Type:", response.headers.get("content-type"))
        print(f"{label}> mcp-session-id:", sid)
        print(f"{label}> 响应体首 160 字:", response.text[:160])
        return response


async def modern_client_round(round_label: str, direct_call: bool) -> None:
    """SDK client 一轮：tools/list 与 tools/call 读数（现行口径）。

    direct_call=True 时跳过 list_tools 直接 call_tool——二次重连
    用这一形态实测「不经任何准备步骤直呼工具」。
    """
    async with Client(SERVER_URL) as client:
        if not direct_call:
            tools = await client.list_tools()
            print(f"{round_label}> tools/list 共", len(tools.tools), "个工具")
        labs_result = await client.call_tool("list_labs", {})
        print(f"{round_label}> tools/call list_labs isError:", labs_result.is_error)
        print(
            f"{round_label}> structuredContent:",
            json.dumps(labs_result.structured_content, ensure_ascii=False)[:100],
        )
        assert labs_result.is_error is False
        if direct_call:
            records_result = await client.call_tool(
                "get_test_records", {"lab_name": "检测一室", "limit": 2}
            )
            print(f"{round_label}> tools/call get_test_records isError:", records_result.is_error)
            print(
                f"{round_label}> structuredContent:",
                json.dumps(records_result.structured_content, ensure_ascii=False)[:100],
            )
            assert records_result.is_error is False
            assert len(records_result.structured_content["result"]) == 2


def stage1_modern() -> None:
    """STAGE-1：现行口径（2026-07-28）下断线重连=无连接态可失。"""
    print("=== STAGE-1 现行口径（spec 2026-07-28）：裸探针 + SDK client 两连 ===")
    print("--- RAW-MODERN 裸探针：modern 路由单次交换（对照 ch9 PROBE-C）---")
    resp = raw_probe(
        "RAW-MODERN", "tools/list", ENVELOPE_META, method_header="tools/list"
    )
    sid = resp.headers.get("mcp-session-id")
    assert resp.status_code == 200, "modern 直呼 tools/list 应 200"
    assert sid is None, "modern 路由响应不应携带 mcp-session-id"
    print("RAW-MODERN> 判读: 200 且无 mcp-session-id——modern 流量不建传输层会话")

    print("--- CLIENT-1 首次连接：发起调用后断开 ---")
    asyncio.run(modern_client_round("CLIENT-1", direct_call=False))
    # with 块退出即断开：modern 路由无会话 id，退出也不发 DELETE
    print("CLIENT-1> 连接已断开（with 块退出，wire 上无 DELETE 可发）")

    print("--- CLIENT-2 重连：直呼 tools/list 与 tools/call ---")
    asyncio.run(modern_client_round("CLIENT-2", direct_call=True))
    print("PASS> STAGE-1：重连直呼成功，modern 口径无连接态需要恢复")


def stage2_legacy() -> None:
    """STAGE-2：legacy 兼容路径（2025-11-25 revision 对照）的会话面实测。"""
    print("=== STAGE-2 legacy 兼容路径对照（spec 2025-11-25 revision，全程标注）===")
    print("--- LEGACY-INIT：握手期 initialize，签发 mcp-session-id ---")
    resp = raw_probe(
        "LEGACY-INIT", "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
        },
        version_header=None,  # 不带版本头：实测口径下才进入会话管理器
    )
    sid1 = resp.headers.get("mcp-session-id")
    assert resp.status_code == 200 and sid1, "兼容路径 initialize 应 200 并签发会话 id"
    print(f"LEGACY-INIT> 判读: 会话 id 已签发 {sid1[:16]}...")

    print("--- IN-SESSION：同一连接内凭会话 id 直呼 tools/list ---")
    resp = raw_probe("IN-SESSION", "tools/list", {}, session_id=sid1, version_header=None)
    assert resp.status_code == 200
    print("IN-SESSION> 判读: 200——会话内后续请求不再需要 initialize")

    print("--- RECONNECT：新 TCP 连接凭同一会话 id 续用 ---")
    # raw_probe 每次新建 httpx2.Client，即天然的新 TCP 连接池：
    # 断线重连在兼容路径下=把同一 mcp-session-id 挂到新连接上
    resp = raw_probe("RECONNECT", "tools/list", {}, session_id=sid1, version_header=None)
    assert resp.status_code == 200, "新 TCP 连接凭原会话 id 应续用成功"
    print("RECONNECT> 判读: 200——连接态存于 server 侧，重连即续用原会话")

    print(f"--- IDLE-EXPIRE：静默 {IDLE_TIMEOUT + 2:.0f} 秒（空闲超时 {IDLE_TIMEOUT} 秒）---")
    time.sleep(IDLE_TIMEOUT + 2.0)
    resp = raw_probe("IDLE-EXPIRE", "tools/list", {}, session_id=sid1, version_header=None)
    assert resp.status_code == 404, "超时回收后的旧会话 id 应 404"
    print("IDLE-EXPIRE> 判读: 404——空闲超时后 server 已回收会话，客户端须重开")

    print("--- RE-OPEN + DELETE：重开会话并显式终止 ---")
    resp = raw_probe(
        "RE-OPEN", "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
        },
        version_header=None,
    )
    sid2 = resp.headers.get("mcp-session-id")
    assert resp.status_code == 200 and sid2 and sid2 != sid1, "重开应得到新会话 id"
    print(f"RE-OPEN> 判读: 新会话 id {sid2[:16]}...（与旧 id 不同）")
    with httpx2.Client(timeout=10.0) as http:
        del_resp = http.delete(SERVER_URL, headers={"mcp-session-id": sid2})
        print("DELETE> 状态码:", del_resp.status_code)
        assert del_resp.status_code == 200, "DELETE 终止会话应 200"
    resp = raw_probe("AFTER-DELETE", "tools/list", {}, session_id=sid2, version_header=None)
    assert resp.status_code == 404, "显式终止后的会话 id 应 404"
    print("AFTER-DELETE> 判读: 404——DELETE 后同 id 立即失效")
    print("PASS> STAGE-2：签发/续用/超时回收/显式终止四步读数齐全")


def stage3_shutdown(proc: subprocess.Popen, log_path: str) -> int:
    """STAGE-3：受控关停并回收 server 侧日志与客户端读数互证。"""
    print("=== STAGE-3 受控关停 + server 侧日志互证 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    exit_code = proc.wait(timeout=30)
    port_closed = wait_for_port(False, timeout_seconds=10.0)
    print("STAGE-3> 子进程退出码:", exit_code, "端口已释放:", port_closed)
    with open(log_path, encoding="utf-8") as f:
        log_text = f.read()
    # 只取与会话生命周期相关的日志行：三类各举一条即可与客户端读数互证
    keys = ["Created new transport with session ID", "idle timeout", "Terminating session"]
    for key in keys:
        lines = [line for line in log_text.splitlines() if key in line]
        print(f"SRVLOG> 「{key}」命中 {len(lines)} 行:")
        for line in lines:
            print("SRVLOG>", line.strip()[:150])
        if not lines:
            print(f"FAIL> server 日志缺「{key}」")
            return 1
    if not port_closed or "Application shutdown complete" not in log_text:
        print("FAIL> 优雅关停证据不齐")
        return 1
    print("PASS> STAGE-3：会话开设/超时回收/终止三类日志与客户端读数互证")
    return 0


def main() -> int:
    print("=== STAGE-0 启动实验 server（port=8211, session_idle_timeout=6.0）===")
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable, os.path.join(HERE, "server.py"),
            "--port", str(PORT), "--session-idle-timeout", str(IDLE_TIMEOUT),
        ],
        stdout=log, stderr=subprocess.STDOUT,
        # CTRL_BREAK 只能发给进程组（lifecycle_demo 同款实测口径）
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        if not wait_for_port(True):
            print("FAIL> 端口 30s 未就绪")
            return 1
        print("STAGE-0> 端口", PORT, "就绪")
        stage1_modern()
        stage2_legacy()
        return stage3_shutdown(proc, log.name)
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        if proc.poll() is None:
            proc.kill()
        log.close()


if __name__ == "__main__":
    sys.exit(main())
