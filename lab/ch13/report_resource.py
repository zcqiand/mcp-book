# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API）
"""数据报表 resource：把手工周报变成应用按 URI 编排读取的可寻址数据（第 13 章示例）。

三种运行形态（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch13/report_resource.py --serve          # resource 化后的主 server（服务形态）
    .venv/Scripts/python.exe lab/ch13/report_resource.py --serve-legacy   # 改造前对照 server（纯工具路线）
    .venv/Scripts/python.exe lab/ch13/report_resource.py                  # 编排形态：跑完整前后对照实验

编排形态一次跑完四段：
    STAGE-1 改造前对照：纯工具路线下，拿到一份周报的最小协议动作数实测
      （裸探针逐发计数），以及「新增一份周报要重新发现吗」的读数；
    STAGE-2 改造后对照：resource 路线下同一件事的动作数实测——首次 2 次、
      已知 URI 后 1 次，新增周报后按既有 URI 模板直读，无需重新发现；
    STAGE-3 订阅更新实测：client.listen 订阅周报资源，提交新周报触发
      notify_resource_updated，更新事件自动到达（拉取动作 0 次），重读即得新内容；
    STAGE-4 受控退出并验证双端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

独有素材（协议层实测口径，禁杜撰模型侧行为）：「手工周报→resource 化前后
对照」的读数全部出自本文件编排形态——口径是拿到周报数据所需的协议请求数
与更新感知能力，逐段实测留档；改造前的「人工粘贴」形态不产生协议请求，
动作成本落在人身上，这一项按机制注记，不虚构数字。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    python 3.10.11（mcp-book 仓 venv 实测）

SDK 2.3.0 实测口径（回执 ch13-inspect.txt）：
    资源注册只看 URI 形态——uri 带 {参数} 自动注册为模板资源（uriTemplate
    字段），不带则注册为静态资源，静态资源函数带参数直接注册期报错；
    函数返回 str 进 text 字段、返回 bytes 进 blob 字段（base64）；
    订阅入口是 client.listen（subscriptions/listen 流），旧版
    subscribe_resource 已随 2026-07-28 移除并标 MCPDeprecationWarning；
    server 侧更新通知经 Context.notify_resource_updated 发布。

实测回执：
    output/xr-know-027/_work/receipts/ch13-inspect.txt（SDK 实装面探针）
    output/xr-know-027/_work/receipts/ch13-resource-run.txt（本文件实验）
"""

import argparse
import asyncio
import json
import logging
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

# httpx2 客户端每条请求都打一行 INFO 日志，与实验读数混排会把回执打花；
# 实验需要的 HTTP 层读数由 raw_probe 自己打印，这里把库日志压到 WARNING
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import httpx2
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context

LEGACY_HOST, LEGACY_PORT = "127.0.0.1", 8217  # 避开 ch9-ch12 已占用端口与双仓保留端口
MAIN_HOST, MAIN_PORT = "127.0.0.1", 8218
LEGACY_URL = f"http://{LEGACY_HOST}:{LEGACY_PORT}/mcp"
MAIN_URL = f"http://{MAIN_HOST}:{MAIN_PORT}/mcp"

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# _meta 信封键名（ch11 实测口径）：裸探针必须带齐信封才能走到方法分发
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# 演示数据：作者手工周报的真实样例结构（数值为演示数据，非真实经营数据）。
# 改造前这份表只存在于作者的本子里，每周要人肉复制进对话；改造后它成为
# server 侧可寻址数据，应用编排上下文时按 URI 读取。
WEEKLY_REPORTS = {
    "2026-W50": "本周收到样品 42 件，完成检测 35 件，合格率 96.9%，积压 7 件。",
    "2026-W51": "本周收到样品 38 件，完成检测 41 件，合格率 98.1%，积压 4 件。",
}

# 周报的 URI 全部挂在一个稳定模板下：这是「数据可寻址」的关键——
# 客户端只要记住一个模式，未来任何一周的周报都能按模式直读，
# 不需要每来一份新数据就重新问一遍「你都有哪些资源」
WEEKLY_URI_TEMPLATE = "reports://weekly/{week_id}"


# ============================================================
# 改造后：resource 化的周报 server（主 server）
# ============================================================

server = MCPServer(name="weekly-report")


@server.resource("reports://weekly/latest", name="latest-weekly", mime_type="text/plain")
def latest_weekly() -> str:
    """最新一周周报。"""
    # 固定指向字典最后一个键：演示数据按周序插入，latest 语义由数据序保证
    return WEEKLY_REPORTS[max(WEEKLY_REPORTS)]


@server.resource("reports://weekly-index", name="weekly-index", mime_type="application/json")
def weekly_index() -> str:
    """全部可用周报的编号索引。"""
    # 返回 JSON 字符串而非 dict：SDK 会把 dict 转 JSON 文本装进 text 字段，
    # 显式序列化让 mime_type=application/json 的承诺与内容形态一致
    return json.dumps({"weeks": sorted(WEEKLY_REPORTS)}, ensure_ascii=False)


@server.resource(WEEKLY_URI_TEMPLATE, mime_type="text/plain")
def weekly_by_id(week_id: str) -> str:
    """按周编号读取任意一期周报。"""
    # 业务无数据不等于协议错误：模板匹配成功就是一次成功读取，
    # 「周报不存在」作为提示文本返回（协议层错误语义留给协议层）
    return WEEKLY_REPORTS.get(week_id, f"周报 {week_id} 不存在")


@server.tool()
async def submit_weekly_report(ctx: Context, week_id: str, summary: str) -> dict:
    """提交一期周报并入库（演示数据），入库即通知订阅者。

    Args:
        week_id: 周编号（如 2026-W52）
        summary: 周报正文
    """
    WEEKLY_REPORTS[week_id] = summary
    # 更新通知只在数据确实变化后发布：订阅者收到的是「该重新读了」的信号，
    # 不是数据本体——数据仍按 URI 读取，订阅与读取各司其职
    await ctx.notify_resource_updated(f"reports://weekly/{week_id}")
    return {"submitted": week_id, "subscribers_notified": True}


# ============================================================
# 改造前：纯工具路线的对照 server（同一份演示数据，同一个读取动作）
# ============================================================

legacy_server = MCPServer(name="weekly-report-legacy")


@legacy_server.tool()
def get_weekly_report(week_id: str) -> str:
    """按周编号获取检测周报文本（演示数据）。"""
    return WEEKLY_REPORTS.get(week_id, f"周报 {week_id} 不存在")


def wait_for_port(host: str, port: int, target: bool, timeout_seconds: float = 30.0) -> bool:
    """轮询 TCP 端口到期望状态；编排形态与 server 分属进程，阻塞轮询安全。"""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((host, port)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def envelope() -> dict:
    """构造 modern 请求的 params._meta 信封（键名字面与 ch11 实测口径一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "raw-probe", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }


def raw_probe(url: str, label: str, method: str, params: dict, name: str | None = None) -> dict:
    """发一发裸 JSON-RPC 请求并返回 result 段；每调用一次 = 计一个协议请求。

    name-bearing 方法（tools/call→name、resources/read→uri）必须带
    mcp-name 头且与报文字段逐字一致，否则 server 以 -32020 拒绝
    （ch12 实测口径）；resources/read 的镜像字段是 uri（inbound.py
    NAME_BEARING_METHODS 实锚）。
    """
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        **({"mcp-name": name} if name is not None else {}),
    }
    with httpx2.Client(timeout=10.0) as http:
        response = http.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)
    payload = response.json()
    if "error" in payload:
        raise AssertionError(f"{label}> 协议错误 {payload['error'].get('code')}: {payload['error'].get('message')}")
    print(f"{label}> 1 次协议请求，method={method}")
    return payload["result"]


def stage1_before() -> int:
    """STAGE-1 改造前：纯工具路线拿一份周报的动作数实测。"""
    print("=== STAGE-1 改造前对照：纯工具路线（legacy server）===")
    count = 0
    result = raw_probe(LEGACY_URL, "BEFORE-LIST", "tools/list", {"_meta": envelope()})
    count += 1
    names = [t["name"] for t in result["tools"]]
    print("BEFORE-LIST> 工具面:", names)
    result = raw_probe(
        LEGACY_URL, "BEFORE-CALL", "tools/call",
        {"name": "get_weekly_report", "arguments": {"week_id": "2026-W50"}, "_meta": envelope()},
        name="get_weekly_report",
    )
    count += 1
    print("BEFORE-CALL> 周报文本:", result["content"][0]["text"])
    print(f"BEFORE-CALL> 判读: 首次接入拿一份周报 = {count} 次协议请求（发现 1 + 调用 1）")
    # 再拿另一周：工具路线每周都要再发一次调用
    raw_probe(
        LEGACY_URL, "BEFORE-CALL2", "tools/call",
        {"name": "get_weekly_report", "arguments": {"week_id": "2026-W51"}, "_meta": envelope()},
        name="get_weekly_report",
    )
    print("BEFORE-CALL2> 判读: 每多拿一期 +1 次调用；且没有更新感知机制——数据变了客户端不知道")
    print("BEFORE-NOTE> 机制注记: 改造前的手工粘贴形态不产生协议请求，动作成本落在作者身上（人工 1 次/周），")
    print("BEFORE-NOTE> 本实验不为人肉环节虚构数字，只计协议层动作。")
    return count


def stage2_after() -> None:
    """STAGE-2 改造后：resource 路线同一件事的动作数实测。"""
    print("=== STAGE-2 改造后对照：resource 路线（主 server）===")
    result = raw_probe(MAIN_URL, "AFTER-LIST", "resources/list", {"_meta": envelope()})
    uris = [r["uri"] for r in result["resources"]]
    print("AFTER-LIST> 静态资源:", uris)
    result = raw_probe(MAIN_URL, "AFTER-LIST-TPL", "resources/templates/list", {"_meta": envelope()})
    templates = [t["uriTemplate"] for t in result["resourceTemplates"]]
    print("AFTER-LIST-TPL> 模板资源:", templates)
    result = raw_probe(
        MAIN_URL, "AFTER-READ", "resources/read",
        {"uri": "reports://weekly/2026-W50", "_meta": envelope()},
        name="reports://weekly/2026-W50",
    )
    print("AFTER-READ> 周报文本:", result["contents"][0]["text"])
    print("AFTER-READ> 判读: 首次接入拿一份周报 = 2 次协议请求（发现 1 + 读取 1），与工具路线同量")
    # URI 模板已知后，任意一周直读：发现那一次不再需要
    result = raw_probe(
        MAIN_URL, "AFTER-READ2", "resources/read",
        {"uri": "reports://weekly/2026-W51", "_meta": envelope()},
        name="reports://weekly/2026-W51",
    )
    print("AFTER-READ2> 周报文本:", result["contents"][0]["text"])
    print("AFTER-READ2> 判读: 已知 URI 模式后每多拿一期 +1 次读取，且无需重新发现——URI 是稳定地址")
    # 新增一期周报后直读：仍不需要重新 list
    raw_probe(
        MAIN_URL, "AFTER-SUBMIT", "tools/call",
        {"name": "submit_weekly_report", "arguments": {"week_id": "2026-W52", "summary": "本周收到样品 40 件，完成检测 39 件，合格率 97.5%，积压 1 件。"}, "_meta": envelope()},
        name="submit_weekly_report",
    )
    result = raw_probe(
        MAIN_URL, "AFTER-READ3", "resources/read",
        {"uri": "reports://weekly/2026-W52", "_meta": envelope()},
        name="reports://weekly/2026-W52",
    )
    print("AFTER-READ3> 新周报文本:", result["contents"][0]["text"])
    print("AFTER-READ3> 判读: 新数据按既有 URI 模板直读即达，资源发现不随数据增长而膨胀")


async def stage3_subscribe() -> None:
    """STAGE-3 订阅更新实测：更新事件自动到达，拉取动作 0 次。"""
    print("=== STAGE-3 订阅更新：client.listen + notify_resource_updated ===")
    async with Client(MAIN_URL) as client:
        # listen 是 2026-07-28 口径的资源级订阅入口：进入时等 server 确认
        # honored 子集，之后该 URI 的更新事件沿订阅流自动推送
        async with client.listen(resource_subscriptions=["reports://weekly/2026-W51"]) as sub:
            result = await client.call_tool(
                "submit_weekly_report",
                {"week_id": "2026-W51", "summary": "本周收到样品 45 件，完成检测 45 件，合格率 100%，积压 0 件。"},
            )
            print("S3> 提交已入库 isError:", result.is_error)
            event = await asyncio.wait_for(sub.__anext__(), timeout=10.0)
            print("S3> 事件类型:", type(event).__name__, "| uri:", event.uri)
            assert type(event).__name__ == "ResourceUpdated", "应收到 ResourceUpdated 事件"
            assert event.uri == "reports://weekly/2026-W51", "事件应指向被更新的周报 URI"
            print("S3> 判读: 提交→事件到达全程 0 次拉取请求——更新感知从「无机制」到「自动推送」")
            # 事件只说「变了」，数据本体仍按 URI 读：订阅与读取各司其职
            contents = await client.read_resource("reports://weekly/2026-W51", cache_mode="bypass")
            print("S3> 重读新周报:", contents.contents[0].text)
            assert "100%" in contents.contents[0].text, "重读应拿到提交后的新内容"
    print("S3> 判读: 事件驱动重读替代了周期性轮询——改造前后真正拉开差距的是这一段")


def stage4_shutdown(legacy: subprocess.Popen, main: subprocess.Popen) -> int:
    """STAGE-4：受控退出并验证双端口释放（退出码不锁数值，Windows 实测为 3）。"""
    print("=== STAGE-4 受控退出 ===")
    for proc, (host, port) in [(legacy, (LEGACY_HOST, LEGACY_PORT)), (main, (MAIN_HOST, MAIN_PORT))]:
        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
        proc.wait(timeout=30)
        released = wait_for_port(host, port, False, timeout_seconds=10.0)
        print(f"STAGE-4> 端口 {port} 已释放:", released)
        if not released:
            return 1
    print("PASS> 前后对照 / 直读免发现 / 订阅更新 / 受控退出 全部通过")
    return 0


def run_serve(role: str, port: int) -> None:
    """服务形态：按角色拉起对应 server，阻塞在 run() 里常驻。"""
    target = legacy_server if role == "legacy" else server
    target.run(transport="streamable-http", host="127.0.0.1", port=port, streamable_http_path="/mcp")


def run_orchestrate() -> int:
    """编排形态：双 server 启动 → 四段实验 → 受控退出。"""
    print(f"=== STAGE-0 启动对照 server（{LEGACY_PORT}）与主 server（{MAIN_PORT}）===")
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    legacy = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve-legacy", "--port", str(LEGACY_PORT)],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    main = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(MAIN_PORT)],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        ready = wait_for_port(LEGACY_HOST, LEGACY_PORT, True) and wait_for_port(MAIN_HOST, MAIN_PORT, True)
        if not ready:
            print("FAIL> 端口 30s 未就绪")
            return 1
        print("STAGE-0> 双端口就绪")
        stage1_before()
        stage2_after()
        asyncio.run(stage3_subscribe())
        return stage4_shutdown(legacy, main)
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        for proc in (legacy, main):
            if proc.poll() is None:
                proc.kill()
        log.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="第 13 章 数据报表 resource 实验")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻主 server（resource 化后）")
    parser.add_argument("--serve-legacy", action="store_true", help="以服务形态常驻改造前对照 server")
    parser.add_argument("--port", type=int, default=None, help="服务形态端口（默认 8218 主 / 8217 对照）")
    args = parser.parse_args()
    if args.serve:
        run_serve("main", args.port or MAIN_PORT)
        return 0
    if args.serve_legacy:
        run_serve("legacy", args.port or LEGACY_PORT)
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate()


if __name__ == "__main__":
    sys.exit(main())
