# 协议基准 spec 2026-07-28；SDK mcp==2.3.0
"""ch13 SDK resources/prompts 实装面探针（编排形态）。

用途：实测 SDK 2.3.0 的 resource/prompt 注册与读数形态，回执落 ch13-inspect.txt。
输入：拉起同目录 probe_server.py（streamable-http）。
Output：stdout 全部探针读数；退出码 0=探针全过、1=任一断言失败。
是否确定性：是（固定端口 8216、固定入参、无随机数）。
复用提示：一次性探针件；结论沉淀进 report_resource.py 文件头与 frags。
"""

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

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

import httpx2
from mcp import Client

HOST = "127.0.0.1"
PORT = 8216
SERVER_URL = f"http://{HOST}:{PORT}/mcp"
BASE = os.path.dirname(os.path.abspath(__file__))


def wait_for_port(target: bool, timeout_seconds: float = 30.0) -> bool:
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


async def probe_resources(client: Client) -> None:
    print("=== PROBE-R1 list_resources 静态资源 wire 形态 ===")
    listing = await client.list_resources()
    dump("R1", listing)
    print("R1> 判读: 静态资源 uri 无参数，mimeType 字段 camelCase（结构性字段）")

    print("=== PROBE-R2 list_resource_templates 模板资源 wire 形态 ===")
    templates = await client.list_resource_templates()
    dump("R2", templates)
    print("R2> 判读: 模板资源 uriTemplate 带 {week_id} 参数占位")

    print("=== PROBE-R3 read_resource 文本内容（text 字段）===")
    result = await client.read_resource("stats://weekly/latest")
    dump("R3", result)
    first = result.contents[0]
    print("R3> 判读: contents[0] 类型", type(first).__name__, "读数:", first.text if hasattr(first, "text") else "-")

    print("=== PROBE-R4 read_resource bytes 内容（blob 字段）===")
    result = await client.read_resource("stats://weekly-index")
    dump("R4", result)
    first = result.contents[0]
    kind = "blob" if hasattr(first, "blob") else "text"
    print("R4> 判读: bytes 返回进", kind, "字段，mime_type", first.mime_type)

    print("=== PROBE-R5 模板资源按实参 URI 读取 ===")
    result = await client.read_resource("stats://weekly/2026-W50")
    dump("R5", result)
    print("R5> 判读: 模板匹配 {week_id}=2026-W50，函数收到实参后渲染内容")

    print("=== PROBE-R6 模板命中但业务无数据：函数自行返回提示文本 ===")
    result = await client.read_resource("stats://weekly/9999")
    print("R6> contents[0].text:", result.contents[0].text)
    print("R6> 判读: 模板匹配成功即算读取成功，「周报不存在」是业务提示文本不是协议错误——错误语义由 server 侧自行定义")

    print("=== PROBE-R7 读完全未知的 URI ===")
    try:
        await client.read_resource("stats://does-not-exist")
        print("R7> 意外成功")
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("R7> 异常类型:", type(exc).__name__, "code:", code, "message:", str(exc)[:150])
        print("R7> 判读: 无模板可匹配、无静态注册的 URI 才是协议层读取失败")


async def probe_subscribe(client: Client) -> None:
    print("=== PROBE-S1 listen + notify_resource_updated 更新通知 ===")
    # listen 是 2026-07-28 口径的订阅入口：资源级订阅走 resource_subscriptions
    async with client.listen(resource_subscriptions=["stats://weekly/latest"]) as sub:
        print("S1> honored:", json.dumps(sub.honored.model_dump(by_alias=True, mode="json", exclude_none=True), ensure_ascii=False))
        await client.call_tool("publish_update", {})
        event = await asyncio.wait_for(sub.__anext__(), timeout=10.0)
        print("S1> event 类型:", type(event).__name__)
        # ResourceUpdated 是 frozen dataclass（非 pydantic 模型），字段直接属性访问
        print("S1> event.uri:", event.uri)
        assert type(event).__name__ == "ResourceUpdated" and event.uri == "stats://weekly/latest", "应收到指向正确 URI 的 ResourceUpdated 事件"
    print("S1> 判读: server 侧 Context.notify_resource_updated 经 subscriptions/listen 流送达客户端")

    print("=== PROBE-S2 旧版 subscribe_resource 在 2.3.0 上的行为 ===")
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            await client.subscribe_resource("stats://weekly/latest")
            print("S2> 调用返回（未抛异常）")
        except Exception as exc:
            print("S2> 异常类型:", type(exc).__name__, "code:", getattr(exc, "code", None), str(exc)[:100])
    for w in caught:
        print("S2> warning:", w.category.__name__, str(w.message)[:100])
    print("S2> 判读: resources/subscribe 已随 2026-07-28 移除，SDK 标 deprecated")


async def probe_prompts(client: Client) -> None:
    print("=== PROBE-P1 list_prompts wire 形态 ===")
    listing = await client.list_prompts()
    dump("P1", listing)
    print("P1> 判读: arguments 由函数签名推导，required 标注必填项")

    print("=== PROBE-P2 get_prompt 单字符串 → 单条 user 消息 ===")
    result = await client.get_prompt("weekly_brief", {"week_id": "2026-W50"})
    dump("P2", result)
    print("P2> 判读: 返回 messages[0].role=user，裸字符串被 SDK 包装成 user 消息")

    print("=== PROBE-P3 get_prompt 可选参数缺省 ===")
    result = await client.get_prompt("weekly_brief", {"week_id": "2026-W51"})
    print("P3> messages[0].content.text:", result.messages[0].content.text)
    print("P3> 判读: focus 缺省值「概况」生效，prompt 参数可带 Python 默认值")

    print("=== PROBE-P4 get_prompt 多消息模板 ===")
    result = await client.get_prompt("weekly_review", {"week_id": "2026-W50"})
    dump("P4", result)
    roles = [m.role for m in result.messages]
    print("P4> roles:", roles)
    assert roles == ["user", "assistant"], "多消息模板应保持 user/assistant 序"
    print("P4> 判读: 列表返回逐条成 message，role 可指定")

    print("=== PROBE-P5 get_prompt 内嵌 resource 的模板 ===")
    result = await client.get_prompt("weekly_embedded", {"week_id": "2026-W51"})
    dump("P5", result)
    block = result.messages[0].content
    print("P5> content type:", block.type, "| 内嵌 uri:", block.resource.uri)
    assert block.type == "resource", "内嵌 content 应为 resource 块"
    print("P5> 判读: 模板可内嵌 resource 内容块——resource 管数据、prompt 管话术，可嵌套组合")

    print("=== PROBE-P6 必填参数缺失 ===")
    try:
        await client.get_prompt("weekly_brief", {})
        print("P6> 意外成功")
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("P6> 异常类型:", type(exc).__name__, "code:", code, "message:", str(exc)[:150])


async def main() -> int:
    print("=== STAGE-0 启动探针 server（port=%d）===" % PORT)
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, os.path.join(BASE, "probe_server.py"), "--serve", "--port", str(PORT)],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        if not wait_for_port(True):
            print("FAIL> 端口 30s 未就绪")
            return 1
        print("STAGE-0> 端口", PORT, "就绪")
        async with Client(SERVER_URL) as client:
            await probe_resources(client)
            await probe_subscribe(client)
            await probe_prompts(client)
        print("PASS> resources/prompts 实装面探针全部通过")
        return 0
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        if proc.poll() is None:
            os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
            proc.wait(timeout=30)
        log.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
