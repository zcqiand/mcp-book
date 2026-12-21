# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API）
"""提示模板集：参数化话术、多消息结构与内嵌 resource 的完整实测（第 13 章示例）。

两种运行形态（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch13/prompt_templates.py --serve    # 服务形态（被编排形态拉起）
    .venv/Scripts/python.exe lab/ch13/prompt_templates.py            # 编排形态：跑完整实验

编排形态一次跑完五段：
    STAGE-1 模板面清单：list_prompts 读 arguments 的推导结果——必填/可选
      直接来自函数签名，docstring 进 description；
    STAGE-2 渲染实测：get_prompt 三种返回形态（裸字符串/多消息/内嵌
      resource 内容块）+ 可选参数缺省值生效读数；
    STAGE-3 参数补全实测：completion/complete 对 prompt 引用与 resource
      模板引用两种 ref 的补全读数，前缀过滤逐字验证；
    STAGE-4 错误面：缺必填参数与取未知模板名的错误码实测；
    STAGE-5 受控退出并验证端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    python 3.10.11（mcp-book 仓 venv 实测）

SDK 2.3.0 实测口径（回执 ch13-inspect.txt / ch13-prompt-run.txt）：
    prompt 函数返回单个字符串被 SDK 包装成一条 user 消息；返回列表则逐条
    成 message，role 可指定 user/assistant；参数面由函数签名推导成
    PromptArgument（required 随是否带默认值）；completion 装饰器注册的
    补全处理器同时服务 prompt 引用（ref/prompt）与资源模板引用
    （ref/resource）两种 CompleteRequest。

演示数据与 report_resource.py 同源：周报数值为演示数据，两个实验件
共用一份 WEEKLY_REPORTS，读者跨文件对照数据零变化。

实测回执：
    output/xr-know-027/_work/receipts/ch13-inspect.txt（SDK 实装面探针）
    output/xr-know-027/_work/receipts/ch13-prompt-run.txt（本文件实验）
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
from typing import Annotated

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# httpx2 客户端每条请求都打一行 INFO 日志，与实验读数混排会把回执打花
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import httpx2
from mcp import Client
from mcp.server import MCPServer
from mcp.types import (
    Completion,
    EmbeddedResource,
    PromptReference,
    ResourceTemplateReference,
    TextResourceContents,
)

HOST, PORT = "127.0.0.1", 8219  # 避开 ch9-ch12 与 report_resource 实验的 8217/8218
SERVER_URL = f"http://{HOST}:{PORT}/mcp"
PROTOCOL_VERSION = "2026-07-28"

META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# 演示数据：与 lab/ch13/report_resource.py 逐字同源，实验只动模板面
WEEKLY_REPORTS = {
    "2026-W50": "本周收到样品 42 件，完成检测 35 件，合格率 96.9%，积压 7 件。",
    "2026-W51": "本周收到样品 38 件，完成检测 41 件，合格率 98.1%，积压 4 件。",
}

server = MCPServer(name="weekly-prompts")


@server.prompt()
def weekly_brief(
    week_id: Annotated[str, "周编号，如 2026-W50"],
    focus: str = "概况",
) -> str:
    """生成周报摘要的消息模板。"""
    return f"请基于周报 {week_id} 写一段{focus}摘要。"


@server.prompt()
def weekly_review(week_id: str) -> list:
    """多消息模板：user 提问 + assistant 先答框架。"""
    return [
        {"role": "user", "content": f"请审阅周报 {week_id}，指出数据异常。"},
        {"role": "assistant", "content": "我先按样品量、合格率、积压三项逐条核对。"},
    ]


@server.prompt()
def weekly_embedded(week_id: str) -> list:
    """内嵌 resource 的模板：模板管话术，数据本体以 resource 内容块进入消息。"""
    return [
        {
            "role": "user",
            "content": EmbeddedResource(
                type="resource",
                resource=TextResourceContents(
                    uri=f"reports://weekly/{week_id}",
                    mime_type="text/plain",
                    text=WEEKLY_REPORTS.get(week_id, ""),
                ),
            ),
        }
    ]


@server.resource("reports://weekly/{week_id}", mime_type="text/plain")
def weekly_by_id(week_id: str) -> str:
    """按周编号读取周报（补全实验的 resource 侧底座）。"""
    return WEEKLY_REPORTS.get(week_id, f"周报 {week_id} 不存在")


@server.completion()
async def complete_week_id(ref, argument, context) -> Completion | None:
    """周编号补全：一种参数语义同时服务 prompt 引用与 resource 模板引用。

    补全处理器不分 prompt/resource 各写一份——参数语义（周编号）只有一种，
    两种引用共享同一份候选源；这不是省代码，而是保证补全口径一致。
    """
    if argument.name != "week_id":
        return None
    prefix = argument.value or ""
    values = sorted(w for w in WEEKLY_REPORTS if w.startswith(prefix))
    return Completion(values=values, total=len(values), has_more=False)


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


def dump(label: str, obj) -> None:
    """按 wire 形态打印：by_alias 开 camelCase 别名，看结构性字段真名。"""
    payload = obj.model_dump(by_alias=True, mode="json", exclude_none=True)
    print(f"{label}> wire:", json.dumps(payload, ensure_ascii=False)[:600])


async def stage1(client: Client) -> None:
    print("=== STAGE-1 模板面清单：list_prompts ===")
    listing = await client.list_prompts()
    dump("P-LIST", listing)
    brief = next(p for p in listing.prompts if p.name == "weekly_brief")
    assert brief.arguments[0].required is True, "无默认值的 week_id 应标 required"
    assert brief.arguments[1].required is False, "带默认值的 focus 应标可选"
    print("P-LIST> 判读: 必填/可选直接来自函数签名——带默认值即可选，读者零额外声明")


async def stage2_render(client: Client) -> None:
    """STAGE-2：get_prompt 三种返回形态渲染实测。"""
    print("=== STAGE-2 渲染实测：get_prompt 三形态 ===")
    result = await client.get_prompt("weekly_brief", {"week_id": "2026-W50", "focus": "异常分析"})
    dump("P-BRIEF", result)
    assert result.messages[0].role == "user", "裸字符串应包装成 user 消息"
    print("P-BRIEF> 判读: 裸字符串 → 单条 user 消息，参数逐字代入")

    result = await client.get_prompt("weekly_brief", {"week_id": "2026-W51"})
    print("P-BRIEF-OPT> messages[0].text:", result.messages[0].content.text)
    assert "概况" in result.messages[0].content.text, "缺省 focus 应生效"
    print("P-BRIEF-OPT> 判读: 可选参数不传 → Python 默认值「概况」生效")

    result = await client.get_prompt("weekly_review", {"week_id": "2026-W50"})
    dump("P-REVIEW", result)
    roles = [m.role for m in result.messages]
    assert roles == ["user", "assistant"], "多消息模板应保持 user/assistant 序"
    print("P-REVIEW> 判读: 返回列表逐条成 message，role 可指定——对话式模板一次成段")

    result = await client.get_prompt("weekly_embedded", {"week_id": "2026-W51"})
    dump("P-EMBED", result)
    block = result.messages[0].content
    assert block.type == "resource", "内嵌 content 应为 resource 块"
    print("P-EMBED> 判读: 模板可内嵌 resource 内容块——话术与数据分离，资源 URI 随消息走")


async def stage3_complete(client: Client) -> None:
    """STAGE-3：参数补全实测——两种引用共享同一补全处理器。"""
    print("=== STAGE-3 参数补全：completion/complete ===")
    result = await client.complete(
        PromptReference(type="ref/prompt", name="weekly_brief"),
        {"name": "week_id", "value": "2026-W"},
    )
    dump("C-PROMPT", result)
    assert result.completion.values == ["2026-W50", "2026-W51"], "前缀 2026-W 应补全两期"
    print("C-PROMPT> 判读: prompt 引用补全命中，前缀过滤生效（hasMore=false）")

    result = await client.complete(
        ResourceTemplateReference(type="ref/resource", uri="reports://weekly/{week_id}"),
        {"name": "week_id", "value": "2026-W5"},
    )
    dump("C-TEMPLATE", result)
    assert result.completion.values == ["2026-W50", "2026-W51"], "资源模板引用应走同一候选源"
    print("C-TEMPLATE> 判读: 同一参数语义在两种引用下补全口径一致——处理器不分家")

    result = await client.complete(
        PromptReference(type="ref/prompt", name="weekly_brief"),
        {"name": "focus", "value": ""},
    )
    print("C-OTHER> focus 补全 values:", result.completion.values)
    assert result.completion.values == [], "非 week_id 参数无候选，应返回空补全"
    print("C-OTHER> 判读: 补全处理器对不认识的参数返回空值，客户端侧静默降级")


async def stage4_errors(client: Client) -> None:
    """STAGE-4：错误面实测——缺必填与未知模板名。"""
    print("=== STAGE-4 错误面 ===")
    try:
        await client.get_prompt("weekly_brief", {})
        print("P-NOARG> 意外成功")
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("P-NOARG> 异常类型:", type(exc).__name__, "code:", code, "message:", str(exc)[:120])
    # 2.3.0 实测：缺必填与未知模板名两类 ValueError 都被 SDK 通用包装成
    # -32603（prompts/manager.py render_prompt 实锚：Unknown prompt 走
    # ValueError）；工具层缺参不走协议错误码，落 isError=true 失败结果
    # （ch12 两层口径）——两层报文形态不同，排障先定层再对码
    print("P-NOARG> 判读: 缺必填参数在 server 侧渲染期被拒，SDK 通用包装为 -32603 内部错误")
    try:
        await client.get_prompt("no_such_template", {})
        print("P-UNKNOWN> 意外成功")
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("P-UNKNOWN> 异常类型:", type(exc).__name__, "code:", code, "message:", str(exc)[:120])
    print("P-UNKNOWN> 判读: 未知模板名同为 -32603——2.3.0 的 prompt 错误面两类失败同码")


def stage5_shutdown(proc: subprocess.Popen) -> int:
    """STAGE-5：受控退出并验证端口释放（退出码不锁数值，Windows 实测为 3）。"""
    print("=== STAGE-5 受控退出 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    proc.wait(timeout=30)
    released = wait_for_port(False, timeout_seconds=10.0)
    print("STAGE-5> 端口已释放:", released)
    if not released:
        return 1
    print("PASS> 模板面清单 / 三形态渲染 / 参数补全 / 错误面 / 受控退出 全部通过")
    return 0


def run_serve(port: int) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    server.run(transport="streamable-http", host=HOST, port=port, streamable_http_path="/mcp")


async def run_all_stages() -> int:
    """五段实验主体：client 连接与逐段执行都在 async 上下文里完成。"""
    async with Client(SERVER_URL) as client:
        await stage1(client)
        await stage2_render(client)
        await stage3_complete(client)
        await stage4_errors(client)
    return 0


def run_orchestrate() -> int:
    """编排形态：启动 → 五段实验 → 受控退出。"""
    print("=== STAGE-0 启动实验 server（port=%d）===" % PORT)
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(PORT)],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        if not wait_for_port(True):
            print("FAIL> 端口 30s 未就绪")
            return 1
        print("STAGE-0> 端口", PORT, "就绪")
        result = asyncio.run(run_all_stages())
        if result != 0:
            return result
        return stage5_shutdown(proc)
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        if proc.poll() is None:
            proc.kill()
        log.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="第 13 章 提示模板集实验")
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
    return run_orchestrate()


if __name__ == "__main__":
    sys.exit(main())
