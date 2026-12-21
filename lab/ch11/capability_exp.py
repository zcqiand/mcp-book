"""capability 清单实验：关掉一项能力，对应功能即时失效（第 11 章示例）。

两种运行形态（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch11/capability_exp.py            # 编排形态（默认）
    .venv/Scripts/python.exe lab/ch11/capability_exp.py --serve    # 服务形态（被编排形态拉起）

    .venv/Scripts/python.exe lab/ch11/capability_exp.py --only multirev
        # 只跑多 revision 对照段（独有素材回执最小复现面）

编排形态一次跑完四段：
    STAGE-1 能力清单基线：裸探针 server/discover 读 server 侧能力清单；
    STAGE-2 开关实验：同一工具（arrange_visit）在客户端声明/不声明
      elicitation capability 两种配置下调用——关掉声明，功能即时失效
      （-32021，报文带 requiredCapabilities）；声明齐全则经 InputRequired
      多轮征求后成功；
    STAGE-3 多 revision 对照：同一 server 对握手期（2025-11-25）流量与
      2026-07-28 流量的 capability 呈现差异；
    STAGE-4 受控退出并验证端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    python 3.10.11（mcp-book 仓 venv 实测）

协议层口径（P001 全称断言限定）：spec 2026-07-28 revision 起协议层无
连接握手与 session 概念，能力协商不再发生在一次性握手报文里，而是随每条
请求的 _meta 信封携带（键 io.modelcontextprotocol/clientCapabilities，
client 侧能力；server 侧能力经 server/discover 应答给出）。legacy 对照
（2025-11-25 revision）的握手期 capabilities 是旧行为，出现处一律标
revision 号。

SDK 2.3.0 实测（回执 ch11-capability-run.txt / ch11-multirev-run.txt）：
客户端声明 elicitation 能力的开关在 SDK Client 构造参数上——传入
elicitation_callback 才声明（client/session.py _build_capabilities 实锚）；
服务端对 resolver 发起的征求先查客户端信封，缺声明直接以 -32021
MISSING_REQUIRED_CLIENT_CAPABILITY 拒绝，报文 data 带 requiredCapabilities
（mcp/server/mcpserver/resolve.py _require_capability 实锚）。

实测回执：output/xr-know-027/_work/receipts/ch11-capability-run.txt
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
from typing import Annotated

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# httpx 客户端每条请求都打一行 INFO 日志，与实验读数混排会把回执打花；
# 实验需要的 HTTP 层读数由 modern_probe 自己打印，这里把库日志压到 WARNING
import logging

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import httpx2
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.server.mcpserver.resolve import Elicit, Resolve
from pydantic import BaseModel

HOST = "127.0.0.1"
PORT = 8214  # 避开 ch9 的 8210 / ch10 的 8211-8213 与双仓保留端口 5207/5107
SERVER_URL = f"http://{HOST}:{PORT}/mcp"

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"
LEGACY_VERSION = "2025-11-25"  # 仅 legacy 对照用，出现处一律标注 revision 号

# _meta 信封键名（mcp_types/_types.py 常量字面）：每条请求自带协议版本与
# 客户端能力——2026-07-28 口径下能力协商发生在每条请求上，不在握手报文里
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# 演示数据与第 4/9/10 章逐字一致：实验只动能力面，读者跨章对照业务数据零变化
LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]


class CityConfirm(BaseModel):
    """征求表单的 schema：spec 规定 elicitation 字段只允许原始类型。"""

    city: str


def ask_city(context: Context) -> Elicit[CityConfirm]:
    """resolver：arrange_visit 的 city 参数不由客户端直接给，向客户端征求。

    返回 Elicit 标记时框架走 InputRequired 多轮流程：先把征求打包进
    InputRequiredResult 返回，客户端补答后再跑一轮拿真结果——这正是
    spec 2026-07-28「server 不能主动调 client」下 multi-round-trip 的
    Resolve 新机制（旧 elicitation/create 服务端发起请求已不可用）。
    """
    return Elicit(message="请确认来访实验室所在城市", schema=CityConfirm)


server = MCPServer(name="lab-query")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    return LABS


@server.tool()
def arrange_visit(
    city: Annotated[CityConfirm, Resolve(ask_city)],
    guest: str,
) -> dict:
    """安排实验室来访（演示）：城市由 resolver 向客户端征求确认。

    参数类型取 schema 本体：resolver 产出即 CityConfirm（征求内容经
    schema 校验后整块注入），工具内取 .city 得原始值。
    """
    return {"visit_city": city.city, "guest": guest}


def wait_for_port(target: bool, timeout_seconds: float = 30.0) -> bool:
    """轮询 TCP 端口到期望状态；编排形态与 server 分属进程，阻塞轮询安全。"""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((HOST, PORT)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def modern_probe(label: str, method: str, params: dict, name: str | None = None) -> httpx2.Response:
    """发一发 2026-07-28 口径的裸 JSON-RPC 请求并打印 HTTP 层原貌。

    头部带 MCP-Protocol-Version 与 MCP-Method（modern 路由分流依据，
    ch10 实测口径）；params._meta 信封带协议版本、clientInfo 与
    clientCapabilities——读响应体必须带超时，防流不闭合挂死脚本。
    """
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        # tools/call 属 name-bearing 方法：须带 mcp-name 头且与报文 name
        # 逐字一致，否则 server 以 -32020 拒绝（首跑实测）
        **({"mcp-name": name} if name is not None else {}),
    }
    with httpx2.Client(timeout=10.0) as http:
        response = http.post(SERVER_URL, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)
        print(f"{label}> 状态码:", response.status_code)
        print(f"{label}> 响应体首 200 字:", response.text[:200])
        return response


def envelope(client_capabilities: dict) -> dict:
    """构造 modern 请求的 params._meta 信封（键名字面与 SDK _make_modern_stamp 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "raw-probe", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: client_capabilities,
    }


async def group_a_declared() -> None:
    """组 A：客户端声明 elicitation capability——征求流程跑通、工具成功。"""
    async def answer_city(context, params):
        # 自动应答回调：生产里这一步是把征求渲染给用户；实验里固定作答
        print("ELICIT-CB> 收到征求:", params.message)
        from mcp.types import ElicitResult
        return ElicitResult(action="accept", content={"city": "广州"})

    # elicitation_callback 传入即声明能力（client/session.py
    # _build_capabilities 实锚：不传回调就不声明 elicitation）
    async with Client(SERVER_URL, elicitation_callback=answer_city) as client:
        result = await client.call_tool("arrange_visit", {"guest": "张三"})
        print("GROUP-A> tools/call arrange_visit isError:", result.is_error)
        print("GROUP-A> content[0].text:", result.content[0].text)
        print("GROUP-A> structuredContent:", json.dumps(result.structured_content, ensure_ascii=False))
        assert result.is_error is False
        assert result.content[0].text.find("广州") >= 0


async def group_b_missing() -> None:
    """组 B：客户端不声明 elicitation capability——同一工具即时失效。"""
    # 不传 elicitation_callback：SDK client 的能力信封里没有 elicitation，
    # server 端 resolver 门控直接拒绝，请求根本不会送到征求环节
    async with Client(SERVER_URL) as client:
        try:
            result = await client.call_tool("arrange_visit", {"guest": "张三"})
            print("GROUP-B> 意外成功 isError:", result.is_error)
            raise AssertionError("组 B 不应成功：未声明 elicitation 却通过了门控")
        except Exception as exc:
            code = getattr(exc, "code", None)
            message = str(exc)
            print("GROUP-B> 异常类型:", type(exc).__name__)
            print("GROUP-B> code:", code)
            print("GROUP-B> message:", message[:120])
            assert code == -32021, "缺失声明应得 -32021 MISSING_REQUIRED_CLIENT_CAPABILITY"
            assert "did not declare" in message


def stage1_inventory() -> dict:
    """STAGE-1：server 侧能力清单基线（modern server/discover 读数）。"""
    print("=== STAGE-1 能力清单基线：RAW-DISCOVER server/discover ===")
    resp = modern_probe("RAW-DISCOVER", "server/discover", {"_meta": envelope({})})
    assert resp.status_code == 200, "server/discover 应 200"
    payload = resp.json()
    result = payload["result"]
    capabilities = result["capabilities"]
    print("RAW-DISCOVER> supported_versions:", result["supportedVersions"])
    print("RAW-DISCOVER> capabilities:", json.dumps(capabilities, ensure_ascii=False, sort_keys=True))
    assert PROTOCOL_VERSION in result["supportedVersions"], "现行 revision 应在支持清单"
    assert "tools" in capabilities, "注册了工具的 server 应声明 tools 能力"
    assert capabilities["tools"]["listChanged"] is True, (
        "2026-07-28 口径下 listChanged 由 subscriptions/listen 是否在服决定（get_capabilities 实锚）"
    )
    print("RAW-DISCOVER> 判读: 能力清单由注册面自动推导，无需手工声明")
    return capabilities


def stage2_switch() -> None:
    """STAGE-2：同一工具在能力声明两种配置下的成败对照。"""
    print("=== STAGE-2 开关实验：elicitation 声明开/关 → arrange_visit 成/败 ===")
    print("--- GROUP-A 客户端声明 elicitation（回调自动应答）---")
    asyncio.run(group_a_declared())
    print("GROUP-A> 判读: 声明齐全 → InputRequired 多轮征求 → 工具成功")
    print("--- GROUP-B 客户端未声明 elicitation ---")
    asyncio.run(group_b_missing())
    print("GROUP-B> 判读: 缺声明 → resolver 门控 -32021 即时拒绝")
    print("--- RAW-OFF 裸探针：信封 clientCapabilities={} 直呼 arrange_visit ---")
    resp = modern_probe(
        "RAW-OFF", "tools/call",
        {"name": "arrange_visit", "arguments": {"guest": "张三"}, "_meta": envelope({})},
        name="arrange_visit",
    )
    payload = resp.json()
    error = payload.get("error")
    assert error is not None, "缺声明裸探针应得 error 信封"
    print("RAW-OFF> error.code:", error["code"])
    print("RAW-OFF> error.message:", error["message"][:120])
    print("RAW-OFF> error.data:", json.dumps(error.get("data"), ensure_ascii=False))
    assert error["code"] == -32021, "wire 层错误码应为 -32021"
    print("RAW-OFF> 判读: 报文 data 带 requiredCapabilities，客户端据此补声明")
    print("--- RAW-ON 裸探针：信封声明 elicitation.form ---")
    declared = {"elicitation": {"form": {}}}
    resp = modern_probe(
        "RAW-ON", "tools/call",
        {"name": "arrange_visit", "arguments": {"guest": "张三"}, "_meta": envelope(declared)},
        name="arrange_visit",
    )
    payload = resp.json()
    assert resp.status_code == 200 and "result" in payload, "声明齐全的裸探针应得 result"
    print("RAW-ON> result 首段:", json.dumps(payload["result"], ensure_ascii=False)[:200])
    print("RAW-ON> 判读: 同一 server 只看信封声明——声明后不再 -32021，改为返回征求")


def stage3_multirev() -> None:
    """STAGE-3：同一 server 对两种 revision 流量的 capability 呈现差异。

    独有素材段：握手期（2025-11-25）initialize 与 2026-07-28
    server/discover 的 capabilities 同源不同形（get_capabilities 的
    era-honest 推导），差异点由实测读数给出，不凭记忆叙述。
    """
    print("=== STAGE-3 多 revision 对照（legacy 流量全程标注 2025-11-25）===")
    with httpx2.Client(timeout=10.0) as http:
        # 不带 MCP-Protocol-Version 头 + 握手期 protocolVersion：进入兼容路径
        # （ch10 实测分流口径），响应为 SSE 事件流
        resp = http.post(
            SERVER_URL,
            json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": LEGACY_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
                },
            },
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        assert resp.status_code == 200, "握手期 initialize 应 200"
        body = resp.text
        data_line = next(line for line in body.splitlines() if line.startswith("data: "))
        result = json.loads(data_line[len("data: "):])["result"]
        print(f"RAW-LEGACY-INIT> 判读: 握手期（{LEGACY_VERSION} revision 对照）initialize 200")
        print("RAW-LEGACY-INIT> protocolVersion:", result.get("protocolVersion"))
        print("RAW-LEGACY-INIT> serverInfo:", json.dumps(result.get("serverInfo"), ensure_ascii=False))
        print("RAW-LEGACY-INIT> capabilities:", json.dumps(result.get("capabilities"), ensure_ascii=False, sort_keys=True))
        legacy_caps = result["capabilities"]
        assert legacy_caps["tools"]["listChanged"] is False, (
            "握手期推导取 NotificationOptions 缺省，listChanged 应为 False"
        )
        assert legacy_caps["resources"]["subscribe"] is False, "握手期 resources.subscribe 缺省 False"
    print("RAW-LEGACY-INIT> 判读: 同一注册面，握手期清单 listChanged=False / subscribe=False")
    print("MULTIREV> 对照结论: modern 清单 listChanged=True（STAGE-1 读数），"
          "legacy 清单全 False——同一 server 两种 revision 两种能力呈现")


def stage4_shutdown(proc: subprocess.Popen) -> int:
    """STAGE-4：受控退出并验证端口释放（退出码不锁数值，Windows 实测为 3）。"""
    print("=== STAGE-4 受控退出 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    proc.wait(timeout=30)
    port_closed = wait_for_port(False, timeout_seconds=10.0)
    print("STAGE-4> 端口已释放:", port_closed)
    if not port_closed:
        return 1
    print("PASS> 能力清单基线 / 开关实验 / 多 revision 对照 / 受控退出 全部通过")
    return 0


def run_serve(port: int) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    server.run(
        transport="streamable-http",
        host=HOST,
        port=port,
        streamable_http_path="/mcp",
    )


def run_orchestrate(port: int, only: str | None = None) -> int:
    """编排形态：启动 → 四段实验 → 受控退出。

    only="multirev" 时只跑 STAGE-0/3/4：独有素材（多 revision capability
    呈现差异）的回执用最小复现面单独留档，避免与开关实验读数混排。
    """
    print("=== STAGE-0 启动实验 server（port=%d）===" % port)
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(port)],
        stdout=log,
        stderr=subprocess.STDOUT,
        # CTRL_BREAK 只能发给进程组：必须以独立进程组拉起（ch10 同款实测口径）
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        if not wait_for_port(True):
            print("FAIL> 端口 30s 未就绪")
            return 1
        print("STAGE-0> 端口", port, "就绪")
        if only == "multirev":
            stage3_multirev()
            return stage4_shutdown(proc)
        stage1_inventory()
        stage2_switch()
        stage3_multirev()
        return stage4_shutdown(proc)
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        if proc.poll() is None:
            proc.kill()
        log.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="第 11 章 capability 清单实验")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻运行")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--only", choices=["all", "multirev"], default="all",
        help="multirev=只跑多 revision 对照段（独有素材回执最小复现面）",
    )
    args = parser.parse_args()
    if args.serve:
        run_serve(args.port)
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate(args.port, only=None if args.only == "all" else args.only)


if __name__ == "__main__":
    sys.exit(main())
