# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API，v2 起 FastMCP 更名）
"""检测场景提示模板集：领域话术参数化、多消息结构与参数补全的完整实测（第 22 章实装件）。

域业务语境逐字对齐冻结仓 v0.1.6-20261210 的 impl/test_records_impl.py：
    六更新字段 parameter_code / standard_code / requirement_code /
    requirement / result / verdict（applyUpdate 镜像，None 跳过）；
    记录编号形态 id = TR-<uuid4>；sample_id 不在更新列（业务键建后恒定）；
    verdict 判值语义（set_verdict 只改 verdict + updatedAt，请求体整体
    缺省时 verdict 置 null）；他人租户行 miss → 404。
模板文案里的字段名与判定口径取自该实码，不另造词面。

两种运行形态（在 mcp-book 仓根）：
    <python> lab/ch22/prompts_templates.py --serve    # 服务形态（被编排形态拉起）
    <python> lab/ch22/prompts_templates.py            # 编排形态：跑完整实验

编排形态一次跑完五段：
    STAGE-1 模板面清单：list_prompts 读 arguments 的推导结果——必填/可选
      直接来自函数签名；
    STAGE-2 三模板展开读数：一句话需求原文 vs 展开后 messages 全文逐字
      对照（登记需求展开 / 记录评审指令 / 判定复核多消息）；
    STAGE-3 参数补全实测：completion/complete 对 record_id 的候选补全，
      前缀过滤逐字验证，不认识的参数返回空补全；
    STAGE-4 错误面：缺必填参数与取未知模板名的错误码实测；
    STAGE-5 受控退出并验证端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

运行环境（批内验证环境，实测 2026-12-17）：
    chapters/_work/verify-ch017/.venv/Scripts/python.exe（python 3.11.7）
    mcp==2.3.0 / mcp-types==2.3.0（spec revision 2026-07-28）
    传输 streamable-http，端口 8230（避开 ch9-ch13 既有实验件 8210-8219）

演示数据：TEST_RECORDS 为内存字典，取值沿 ch18-ch21 既有演示口径
（PM-CONCRETE-COMPRESS / ST-GB50081 / S-2026-0101-01 等），演示数据
非真实经营数据，零库依赖——prompt 模板只产话术不查库，数据面由第 19
章的资源层承担（第 13 章形态判据二）。

实测回执：
    output/xr-know-027/_work/receipts/ch22-prompt-run.txt（本文件实验）
"""

from __future__ import annotations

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

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文模板全文不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# httpx2 客户端每条请求都打一行 INFO 日志，与实验读数混排会把回执打花
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；导入路径 mcp.server.mcpserver，
# v1 旧路径 mcp.server.fastmcp 在 v2 只指向迁移指南，禁用）
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.types import Completion, PromptReference

HOST, PORT = "127.0.0.1", 8230  # 避开 ch9-ch13 既有实验件的 8210-8219
SERVER_URL = f"http://{HOST}:{PORT}/mcp"

# 演示数据非真实经营数据：内存字典沿 ch13 形态，零库依赖。
# 字段取值沿 ch18-ch21 既有演示口径，跨章对照零变化；字段名与
# test_records_impl.py 的 TestRecord DTO 逐字一致
TEST_RECORDS = {
    # 完整件：六更新字段齐备，verdict 已判——评审模板的正例
    "TR-2f8a1c4e-6b30-4d7a-9e15-8c04b7d92a10": {
        "sample_id": "S-2026-0101-01",
        "parameter_code": "PM-CONCRETE-COMPRESS",
        "standard_code": "ST-GB50081",
        "requirement_code": None,
        "requirement": "28d 抗压强度 ≥ 30.0 MPa（C30）",
        "result": "34.2 MPa",
        "verdict": "pass",
    },
    # 待补件：standard_code 与 verdict 双缺——评审与判定复核模板的现场
    "TR-5c93b0d7-1a48-4f62-b3e8-2d91f6c04e57": {
        "sample_id": "S-2026-0103-01",
        "parameter_code": "PM-CONCRETE-COMPRESS",
        "standard_code": None,
        "requirement_code": None,
        "requirement": "7d 抗压强度 ≥ 20.0 MPa（C30 同条件）",
        "result": "24.6 MPa",
        "verdict": None,
    },
}

# 六更新字段逐字镜像 impl/test_records_impl.py 的 _UPDATE_FIELDS——
# 模板文案与实码共用同一份元组，改字段名只改一处，两边永不失配
_UPDATE_FIELDS = (
    "parameter_code",
    "standard_code",
    "requirement_code",
    "requirement",
    "result",
    "verdict",
)

# 各字段的备料口径注解：模板文案的解释词面集中一处，键名与 _UPDATE_FIELDS
# 逐一对齐（sample_id 不在六更新字段内，由模板单独成项）
FIELD_NOTES = {
    "parameter_code": "检测参数编号，如 PM-CONCRETE-COMPRESS",
    "standard_code": "依据标准编号，如 ST-GB50081",
    "requirement_code": "指标要求编号，缺省时以 requirement 原文为准",
    "requirement": "指标要求原文，如「28d 抗压强度 ≥ 30.0 MPa（C30）」",
    "result": "实测结果，如「34.2 MPa」",
    "verdict": "判定结论（pass / fail；尚未判定可暂缺）",
}

server = MCPServer(name="lab-record-prompts")


@server.prompt()
def register_brief(
    request_note: Annotated[str, "一句话登记需求原文，如「帮我把这次抗压试验结果登记了」"],
    sample_id: str = "",
) -> str:
    """一句话检测登记需求展开成规范登记指令。"""
    # sample_hint 的分支承载可选参数的语义：编号随需求给了就直接进指令，
    # 没给就把「先确认样品编号」写进指令，让模板替读者把关而不是含糊带过
    sample_hint = sample_id if sample_id else "由需求原文提供；缺省则先向登记人确认"
    # 备料清单从 _UPDATE_FIELDS 生成而非手抄：字段名与冻结仓实码共用同一份
    # 元组，实码改字段名时模板文案自动跟随，两边永不失配
    numbered_fields = "\n".join(
        f"  {index}. {name}：{FIELD_NOTES[name]}"
        for index, name in enumerate(_UPDATE_FIELDS, start=2)
    )
    return (
        f"检测记录登记指令（由一句话需求展开；原文：{request_note}）\n"
        "\n"
        "请按检测记录登记接口的契约必填字段逐项备料后提交登记：\n"
        f"  1. sample_id：样品编号（{sample_hint}）。"
        "sample_id 为业务键，建后恒定，登记后不可通过更新修改。\n"
        f"{numbered_fields}\n"
        "第 2 至 7 项即检测记录的可更新字段全集（applyUpdate 口径，None 字段跳过）。\n"
        "登记成功后记录编号由系统生成，形态为 TR-<uuid4>，不可自行指定；\n"
        "契约必填校验层 400 前置，缺必填字段不会落库。"
    )


@server.prompt()
def record_review(record_id: Annotated[str, "检测记录编号，TR-<uuid4> 形态"]) -> str:
    """检测记录评审指令：按标准/指标/结果/判定四项逐项核对。"""
    return (
        f"检测记录评审指令（记录编号：{record_id}）\n"
        "\n"
        "请调取该检测记录，按以下顺序逐项核对并输出评审意见：\n"
        "  1. standard_code（依据标准编号）与 parameter_code（检测参数编号）"
        "是否配套；字段缺省即报「待补」，不要代填。\n"
        "  2. requirement_code（指标要求编号）与 requirement（指标要求原文）"
        "是否指向同一指标；编号缺省时以 requirement 原文为准。\n"
        "  3. result（实测结果）是否落在 requirement 的允许范围内。\n"
        "  4. verdict（判定结论）是否与核对结论一致。\n"
        "注意：他人租户的记录取不到——他人租户行 miss → 404，"
        "请回报「记录不存在」，不要重复提交。\n"
        "评审只出意见，不直接改数；确需修正走六字段更新（applyUpdate 口径）：\n"
        + " / ".join(_UPDATE_FIELDS)
        + "，None 字段跳过；sample_id 不在更新列（业务键建后恒定）。"
    )


@server.prompt()
def verdict_recheck(record_id: Annotated[str, "检测记录编号，TR-<uuid4> 形态"]) -> list:
    """判定复核消息：user 提问 + assistant 框架的多消息形态。"""
    return [
        {
            "role": "user",
            "content": (
                f"检测记录 {record_id} 的判定复核：verdict 判值是否成立？"
                "请给出复核结论与依据。"
            ),
        },
        {
            "role": "assistant",
            "content": (
                "我按四步复核：第一步核对 standard_code 与 requirement_code "
                "指向的标准与指标；第二步对照 result 与 requirement 的允许范围；"
                "第三步给出 verdict 判值建议（pass / fail）；第四步如需改判"
                "只走 set_verdict——该端点只改 verdict + updatedAt，其余字段"
                "不动；若请求体整体缺省，verdict 将被置 null（清空判定），"
                "改判前请确认这是预期动作。"
            ),
        },
    ]


@server.completion()
async def complete_record_id(ref, argument, context) -> Completion | None:
    """record_id 补全：候选源即演示记录字典的键集，前缀过滤生效。

    补全处理器只认 record_id 一个参数语义——其余参数一律返回 None
    （客户端侧表现为空补全），与第 13 章口径一致。
    """
    if argument.name != "record_id":
        return None
    prefix = argument.value or ""
    values = sorted(k for k in TEST_RECORDS if k.startswith(prefix))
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


def print_header() -> None:
    """回执头部：环境、依赖、端口与受控退出声明一次申报清楚。"""
    print("===== ch022 检测场景 prompt 模板集实测回执 =====")
    print("date: 2026-12-17")
    print("case repo: lab-management-system-fastapi @ v0.1.6-20261210"
          "（冻结快照只读摘录；演示数据非真实经营数据）")
    print("python: 3.11.7（chapters/_work/verify-ch017/.venv）")
    print("dep: mcp==2.3.0 / mcp-types==2.3.0（spec revision 2026-07-28）")
    print("transport: streamable-http  port: 8230")
    print("受控声明: server 进程由编排形态拉起，STAGE-5 发 CTRL_BREAK "
          "受控退出并验证端口释放；退出码 0=全部断言通过")
    print("---")


def print_messages(label: str, result) -> None:
    """展开后 messages 全文逐字打印：对照读数只认全文，不截断不转写。"""
    for index, message in enumerate(result.messages):
        print(f"{label}> messages[{index}].role: {message.role}")
        print(f"{label}> messages[{index}].content:")
        print(message.content.text)


async def stage1(client: Client) -> None:
    print("=== STAGE-1 模板面清单：list_prompts ===")
    listing = await client.list_prompts()
    payload = listing.model_dump(by_alias=True, mode="json", exclude_none=True)
    print("P-LIST> wire:", json.dumps(payload, ensure_ascii=False)[:700])
    names = {p.name for p in listing.prompts}
    assert names == {"register_brief", "record_review", "verdict_recheck"}, (
        f"模板名集合失配: {names}"
    )
    brief = next(p for p in listing.prompts if p.name == "register_brief")
    assert brief.arguments[0].required is True, "无默认值的 request_note 应标 required"
    assert brief.arguments[1].required is False, "带默认值的 sample_id 应标可选"
    print("P-LIST> 判读: 必填/可选直接来自函数签名——带默认值即可选，读者零额外声明")


async def stage2_expand(client: Client) -> None:
    """STAGE-2：三模板展开读数，展开前后逐字对照。"""
    print("=== STAGE-2 三模板展开读数：原文 vs 展开后 messages 全文 ===")

    note = "帮我把这次抗压试验结果登记了，样品编号 S-2026-0101-01"
    print("BEFORE-CALL> 一句话需求原文:", note)
    result = await client.get_prompt("register_brief", {"request_note": note})
    print_messages("AFTER-EXPAND", result)
    text = result.messages[0].content.text
    assert result.messages[0].role == "user", "裸字符串应包装成单条 user 消息"
    # 字段词面与域业务语境逐字对齐：六个可更新字段名 + 编号形态 + 400 前置
    for token in (*_UPDATE_FIELDS, "TR-<uuid4>", "400 前置"):
        assert token in text, f"展开文本缺域词面: {token}"
    print("AFTER-EXPAND> 判读: 一句话需求展开成七项备料指令，"
          "字段名与判定口径逐字取自 test_records_impl.py")

    result = await client.get_prompt(
        "record_review", {"record_id": "TR-5c93b0d7-1a48-4f62-b3e8-2d91f6c04e57"}
    )
    print_messages("AFTER-REVIEW", result)
    text = result.messages[0].content.text
    for token in ("他人租户行 miss → 404", "None 字段跳过", "sample_id 不在更新列"):
        assert token in text, f"评审指令缺域词面: {token}"
    print("AFTER-REVIEW> 判读: 评审四项核对顺序固定，miss 语义与更新口径进指令")

    result = await client.get_prompt(
        "verdict_recheck", {"record_id": "TR-2f8a1c4e-6b30-4d7a-9e15-8c04b7d92a10"}
    )
    print_messages("AFTER-RECHECK", result)
    roles = [m.role for m in result.messages]
    assert roles == ["user", "assistant"], f"多消息模板应保持 user/assistant 序: {roles}"
    assert "只改 verdict + updatedAt" in result.messages[1].content.text
    assert "verdict 将被置 null" in result.messages[1].content.text
    print("AFTER-RECHECK> 判读: 返回列表逐条成 message，role 可指定——"
          "对话式模板一次成段，改判口径（verdict 置 null 边界）进 assistant 框架")


async def stage3_complete(client: Client) -> None:
    """STAGE-3：参数补全实测——候选源即演示记录键集。"""
    print("=== STAGE-3 参数补全：completion/complete ===")
    result = await client.complete(
        PromptReference(type="ref/prompt", name="record_review"),
        {"name": "record_id", "value": "TR-"},
    )
    payload = result.model_dump(by_alias=True, mode="json", exclude_none=True)
    print("C-RECORD> wire:", json.dumps(payload, ensure_ascii=False)[:600])
    assert result.completion.values == sorted(TEST_RECORDS), "前缀 TR- 应补全两条演示记录"
    print("C-RECORD> 判读: prompt 引用补全命中，前缀过滤生效（hasMore=false）")

    result = await client.complete(
        PromptReference(type="ref/prompt", name="record_review"),
        {"name": "record_id", "value": "TR-5c93"},
    )
    print("C-PREFIX> record_id 补全 values:", result.completion.values)
    assert result.completion.values == ["TR-5c93b0d7-1a48-4f62-b3e8-2d91f6c04e57"], (
        "前缀 TR-5c93 应只命中待补件一条"
    )
    print("C-PREFIX> 判读: 缩短前缀命中收窄到单条——补全是客户端填参辅助，不改变必填与否")

    result = await client.complete(
        PromptReference(type="ref/prompt", name="record_review"),
        {"name": "request_note", "value": ""},
    )
    print("C-OTHER> request_note 补全 values:", result.completion.values)
    assert result.completion.values == [], "非 record_id 参数无候选，应返回空补全"
    print("C-OTHER> 判读: 补全处理器对不认识的参数返回空值，客户端侧静默降级")


async def stage4_errors(client: Client) -> None:
    """STAGE-4：错误面实测——缺必填与未知模板名。"""
    print("=== STAGE-4 错误面 ===")
    try:
        await client.get_prompt("register_brief", {})
        print("P-NOARG> 意外成功")
        raise AssertionError("缺必填参数应失败")
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("P-NOARG> 异常类型:", type(exc).__name__, "code:", code,
              "message:", str(exc)[:120])
        # 2.3.0 实测：缺必填的 ValueError 被 SDK 通用包装成 -32603（内部
        # 错误）；工具层缺参不走协议错误码，落 isError=true 失败结果
        # （第 12 章两层口径）——排障先看报文落在哪层再对码
        assert code == -32603, f"缺必填参数预期 -32603，实测 {code}"
    print("P-NOARG> 判读: 缺必填参数在 server 侧渲染期被拒，SDK 通用包装为 -32603 内部错误")

    try:
        await client.get_prompt("no_such_template", {})
        print("P-UNKNOWN> 意外成功")
        raise AssertionError("未知模板名应失败")
    except Exception as exc:
        code = getattr(exc, "code", None)
        print("P-UNKNOWN> 异常类型:", type(exc).__name__, "code:", code,
              "message:", str(exc)[:120])
        assert code == -32603, f"未知模板名预期 -32603，实测 {code}"
    print("P-UNKNOWN> 判读: 未知模板名同为 -32603——2.3.0 的 prompt 错误面两类失败同码")


def stage5_shutdown(proc: subprocess.Popen) -> int:
    """STAGE-5：受控退出并验证端口释放（server 进程退出码不锁数值，Windows 实测为 3）。"""
    print("=== STAGE-5 受控退出 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    proc.wait(timeout=30)
    released = wait_for_port(False, timeout_seconds=10.0)
    print("STAGE-5> 端口已释放:", released)
    if not released:
        return 1
    print("PASS> 模板面清单 / 三模板展开对照 / 参数补全 / 错误面 / 受控退出 全部通过")
    return 0


def run_serve(port: int) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    server.run(transport="streamable-http", host=HOST, port=port, streamable_http_path="/mcp")


async def run_all_stages() -> int:
    """五段实验主体：client 连接与逐段执行都在 async 上下文里完成。"""
    async with Client(SERVER_URL) as client:
        await stage1(client)
        await stage2_expand(client)
        await stage3_complete(client)
        await stage4_errors(client)
    return 0


def run_orchestrate() -> int:
    """编排形态：回执头部 → 启动 → 五段实验 → 受控退出。"""
    print_header()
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
    parser = argparse.ArgumentParser(description="第 22 章 检测场景提示模板集实验")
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
