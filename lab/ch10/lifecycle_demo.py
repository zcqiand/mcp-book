"""生命周期状态示例：run() 启动 / 常驻 / 受控退出全循环（第 10 章示例）。

两种运行形态（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch10/lifecycle_demo.py            # 编排形态（默认）
    .venv/Scripts/python.exe lab/ch10/lifecycle_demo.py --serve    # 服务形态（被编排形态拉起）

编排形态一次跑完三段：拉起服务形态子进程（启动）→ SDK client 工具面
检查（常驻）→ 向子进程发 CTRL_BREAK 信号并验证端口释放（受控退出）。
全程读数打印 stdout，退出码 0=三段全过、1=任一断言失败。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    python 3.10.11（mcp-book 仓 venv 实测）

协议层口径（P001 全称断言限定）：spec 2026-07-28 revision 起，
协议层已无连接握手与 session 概念（legacy 对照统一标 revision 号）。
本文件里出现的 session_idle_timeout / max_sessions / mcp-session-id
全部是 SDK 2.3.0 传输层实现字面（清单 9-2 实锚），不是协议层概念。
SDK 2.3.0 实测（回执 ch10-reconnect-run.txt 有全程读数）：
携带握手期版本头的流量才进入传输层会话管理器；带 2026-07-28
版本头的请求走 modern 单次交换路径，不建传输层会话，响应不带
mcp-session-id 头。

受控退出机制（Windows 实测）：编排形态以 CREATE_NEW_PROCESS_GROUP
拉起服务形态子进程，向进程组发 CTRL_BREAK_EVENT；uvicorn 捕获信号
后走优雅关停，日志依次出现 Shutting down → session manager shutting
down → Application shutdown complete → Finished server process，
随后端口释放。POSIX 下等价做法是向子进程发 SIGINT/SIGTERM（uvicorn
同样优雅关停）；Windows 上对子进程直接发 SIGTERM 是硬杀，不走关停
日志，故本示例只用 CTRL_BREAK。
实测退出码为 3（Windows 控制台信号投递读数，非 0），因此编排形态
的验收判据是关停日志齐全 + 端口释放，不锁退出码数值。

实测回执：output/xr-know-027/_work/receipts/ch10-lifecycle-run.txt
（编排形态一次完整运行的命令+结果逐字留档）
"""

import argparse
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

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
from mcp import Client
from mcp.server import MCPServer

HOST = "127.0.0.1"
PORT = 8212  # 避开 ch9 的 8210 与随书双仓保留端口 5207/5107
SERVER_URL = f"http://{HOST}:{PORT}/mcp"

# 演示数据与工具注册沿用第 4/9 章口径（检测记录查询工具在本文件
# 省去：生命周期示例只关心启停外壳，一个只读工具足够支撑常驻段读数）。
# 读者跨章对照时，差异应且仅应在文件头与编排段。
LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]

server = MCPServer(name="lab-query")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    # 2.3.0 必须 @server.tool() 带括号调用（ch4 实锚：裸写抛 TypeError）
    return LABS


def wait_for_port(target: bool, timeout_seconds: float = 30.0) -> bool:
    """轮询 TCP 端口到期望状态（True=可连 / False=已释放）。

    阻塞 socket 在这里是安全的：编排形态与 server 分属两个进程，
    阻塞轮询只发生在编排进程里，不会饿死任何事件循环。对照教训：
    探针与 server 同进程同循环时必须用 await 轮询，阻塞 time.sleep
    会让尚未开始执行的 serve 协程 30 秒拿不到运行机会（首跑实测）。
    """
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((HOST, PORT)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def run_serve(port: int) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    # session_idle_timeout / max_sessions 是传输层会话管理器参数面
    # （清单 9-2 实锚 run_streamable_http_async keyword-only 参数）。
    # 这里显式写出 SDK 默认值 1800/10000，让读者在清单上看到参数面
    # 全貌；2026-07-28 口径下 modern 流量不走会话管理器，这两个参数
    # 只作用于握手期口径的兼容流量（无版本头或握手期头值，回执读数在案）。
    server.run(
        transport="streamable-http",
        host=HOST,
        port=port,
        streamable_http_path="/mcp",
        session_idle_timeout=1800,
        max_sessions=10000,
    )


async def client_checks() -> None:
    """常驻段读数：SDK client 对正在运行的 server 做工具面检查。"""
    # Client 接 URL 字符串即走 Streamable HTTP 连入（ch9 实锚）；
    # mode="auto" 先探测 server/discover 再按结果定协议版本，
    # 客户端代码里看不到任何握手步骤。
    async with Client(SERVER_URL) as client:
        tools = await client.list_tools()
        print("RESIDENT> tools/list 共", len(tools.tools), "个工具")
        labs_result = await client.call_tool("list_labs", {})
        print("RESIDENT> tools/call list_labs isError:", labs_result.is_error)
        print(
            "RESIDENT> structuredContent:",
            json.dumps(labs_result.structured_content, ensure_ascii=False)[:120],
        )
        assert labs_result.is_error is False
        assert len(labs_result.structured_content["result"]) == 3


def run_orchestrate(port: int) -> int:
    """编排形态：启动 → 常驻 → 受控退出三段全循环。"""
    print("=== STAGE-1 启动：拉起服务形态子进程 ===")
    # 子进程日志落临时文件而非管道：管道缓冲写满会卡死读端，
    # 临时文件随时可读，跑完再取关停日志做验收证据
    log = tempfile.NamedTemporaryFile(
        "w", suffix=".log", delete=False, encoding="utf-8"
    )
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(port)],
        stdout=log,
        stderr=subprocess.STDOUT,
        # CTRL_BREAK 只能发给进程组：必须以独立进程组拉起，
        # 否则 WinError 87（首跑实测）；venv 的 python.exe 是启动器壳，
        # 信号按进程组送达壳下的真实解释器进程（实测有效）
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    print(f"STAGE-1> 子进程 PID={proc.pid}，日志={log.name}")
    if not wait_for_port(True):
        proc.kill()
        log.close()
        print("FAIL> 端口 30s 未就绪")
        return 1
    print(f"STAGE-1> 端口 {PORT} 就绪")

    print("=== STAGE-2 常驻：SDK client 工具面检查 ===")
    asyncio.run(client_checks())

    print("=== STAGE-3 受控退出：CTRL_BREAK → 优雅关停 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    exit_code = proc.wait(timeout=30)
    port_closed = wait_for_port(False, timeout_seconds=10.0)
    log.close()
    with open(log.name, encoding="utf-8") as f:
        log_text = f.read()
    os.unlink(log.name)
    # 关停验收不锁退出码数值（Windows 实测为 3），锁两条硬证据：
    # 优雅关停日志齐全 + 端口确认释放
    markers = [
        "Application startup complete",
        "Application shutdown complete",
        "Finished server process",
    ]
    for marker in markers:
        found = marker in log_text
        print(f"STAGE-3> 日志含「{marker}」: {found}")
        if not found:
            print("FAIL> 关停日志缺行")
            return 1
    print("STAGE-3> 子进程退出码:", exit_code, "（Windows 信号投递实测读数）")
    print("STAGE-3> 端口已释放:", port_closed)
    if not port_closed:
        return 1
    print("PASS> 启动 / 常驻 / 受控退出全循环通过")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="第 10 章生命周期全循环示例")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻运行")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if args.serve:
        run_serve(args.port)
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate(args.port)


if __name__ == "__main__":
    sys.exit(main())
