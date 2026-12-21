"""带错误分支的工具集实验：业务层失败、故意失败用例与两层错误形态（第 12 章示例）。

两种运行形态（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch12/toolset_errors.py            # 编排形态（默认）
    .venv/Scripts/python.exe lab/ch12/toolset_errors.py --serve    # 服务形态（被编排形态拉起）

编排形态一次跑完五段：
    STAGE-1 正常路径对照：list_tools 看模型看到的工具面，query_sample
      成功读数（isError=false、structuredContent 有值，双轨字段同框）；
    STAGE-2 业务层错误分支：未知编号与测量值越界走 ToolError——
      客户端拿到 isError=true 的失败结果，结构化错误负载（error_code/
      retryable/hint）以 JSON 文本进 content；枚举错值则在入口校验层
      被拒，message 列出合法取值；
    STAGE-3 故意失败用例：deliberate_fail 按 failure_class 可复现触发
      三档失败——两档预期失败带结构化负载，一档 crash 对照显示原始文本
      不上报（client 只见 generic message）；
    STAGE-4 协议层对照：裸探针不带 mcp-name 头直呼 tools/call，
      得 JSON-RPC error 信封（-32020）——工具层失败走 isError 结果、
      协议层拒绝走 error 信封，两层故障在报文上形态不同；
    STAGE-5 受控退出并验证端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    python 3.10.11（mcp-book 仓 venv 实测）

spec 2026-07-28 实测口径（回执 ch12-toolset-run.txt）：
工具层失败的 wire 形态是 result.isError=true，失败说明进 content 文本，
structuredContent 不随失败结果下发（server.py:455 实锚，2.3.0 源码：
CallToolResult(content=[TextContent(...)], is_error=True)）；业务方要给
模型可读的结构化错误负载，只能把 JSON 序列进 message 文本——这正是
本章错误分支工具的写法。协议层拒绝（如 name-bearing 方法缺 mcp-name
头）才是 error 信封，与 ch8 的 -32602 读数同一形态。

实测回执：output/xr-know-027/_work/receipts/ch12-toolset-run.txt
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
from typing import Literal

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# httpx/httpx2 每条请求都打一行 INFO 日志，与实验读数混排会把回执打花；
# 实验需要的 HTTP 层读数由 raw_probe 自己打印，这里把库日志压到 WARNING
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import httpx2
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

HOST = "127.0.0.1"
PORT = 8215  # 避开 ch9 的 8210 / ch10 的 8211-8213 / ch11 的 8214 与双仓保留端口

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# _meta 信封键名（ch11 实测口径）：裸探针必须带齐信封才能走到 name 校验
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# 演示数据与第 4/9/10/11 章同源：样品挂在三个实验室下，实验只动错误面，
# 读者跨章对照业务数据零变化。range_min/range_max 是该样品测量值的合法区间，
# submit_test_result 的越界错误分支据此判定。
SAMPLES = {
    "S-2024-0101": {"sample_code": "S-2024-0101", "lab_name": "检测一室", "item": "混凝土抗压强度", "range_min": 20.0, "range_max": 80.0},  # 演示数据
    "S-2024-0201": {"sample_code": "S-2024-0201", "lab_name": "检测二室", "item": "钢筋拉伸强度", "range_min": 300.0, "range_max": 600.0},  # 演示数据
    "S-2024-0301": {"sample_code": "S-2024-0301", "lab_name": "环境实验室", "item": "室内空气甲醛浓度", "range_min": 0.0, "range_max": 0.1},  # 演示数据
}


def error_payload(error_code: str, message: str, retryable: bool, hint: str, **extra: object) -> str:
    """把结构化错误负载序列成 JSON 文本塞进 ToolError。

    为什么负载走 message 文本而不是别的通道：2.3.0 实测 isError=true
    的结果不带 structuredContent（server.py:455 实锚），content 文本是
    模型唯一能读到的失败说明——负载 JSON 化后模型仍可解析出
    error_code/retryable/hint 据此自恢复，字段名保持业务侧 snake_case
    口径（W2 双轨：结构性字段归协议 camelCase，业务字段归数据 snake_case）。
    """
    body = {"error_code": error_code, "message": message, "retryable": retryable, "hint": hint, **extra}
    return json.dumps(body, ensure_ascii=False)


server = MCPServer(name="error-demo")


@server.tool()
def list_samples() -> list[dict[str, object]]:
    """返回全部在库样品的清单（演示数据）。"""
    # 正常路径对照用的只读工具：错误分支实验先给出「一切正常时长什么样」的基线
    return [dict(sample) for sample in SAMPLES.values()]


@server.tool()
def query_sample(sample_code: str) -> dict[str, object]:
    """按样品编号查询样品档案（演示数据）。

    编号不存在时返回结构化错误负载（error_code=SAMPLE_NOT_FOUND），
    hint 指向 list_samples。
    """
    record = SAMPLES.get(sample_code)
    if record is None:
        # 业务层预期失败：查无此件不是程序崩了，给模型可读的重试指引
        raise ToolError(error_payload(
            "SAMPLE_NOT_FOUND",
            f"样品编号不存在: {sample_code}",
            retryable=False,
            hint="先用 list_samples 取有效编号再查询",
        ))
    return record


@server.tool()
def submit_test_result(
    sample_code: str,
    measured_value: float,
    conclusion: Literal["合格", "不合格"],
) -> dict[str, object]:
    """登记样品检测结果（演示数据）。

    Args:
        sample_code: 样品编号，必须已入库
        measured_value: 测量值，须落在该样品的合法区间内
        conclusion: 检验结论，只允许「合格」或「不合格」
    """
    record = SAMPLES.get(sample_code)
    if record is None:
        # 与 query_sample 同码复用：同一类业务错误全仓一个 error_code，
        # 客户端才能按码分支而不是按 message 文本匹配
        raise ToolError(error_payload(
            "SAMPLE_NOT_FOUND",
            f"样品编号不存在: {sample_code}",
            retryable=False,
            hint="先用 list_samples 取有效编号再登记",
        ))
    lo, hi = record["range_min"], record["range_max"]
    if not lo <= measured_value <= hi:
        # 越界是「数据可能是真的，但按标准不收」的预期失败：retryable=true，
        # 把合法区间原样带回，模型据此自查是单位错位还是录入笔误
        raise ToolError(error_payload(
            "VALUE_OUT_OF_RANGE",
            f"测量值 {measured_value} 超出 {record['item']} 合法区间 [{lo}, {hi}]",
            retryable=True,
            hint="核对单位与数值后重试，或确认样品适用标准",
            expected_range=[lo, hi],
            received=measured_value,
        ))
    # 成功回执：业务字段 snake_case；整包经 SDK 转 structuredContent 时
    # 外层结构性字段（isError/structuredContent）是 camelCase——双轨同框
    return {
        "status": "accepted",
        "sample_code": sample_code,
        "item": record["item"],
        "measured_value": measured_value,
        "conclusion": conclusion,
        "record_id": f"REC-NEW-{sample_code.split('-')[-1]}",
    }


@server.tool()
def deliberate_fail(
    failure_class: Literal["not_found", "range_violation", "crash"],
    note: str = "",
) -> dict[str, object]:
    """故意失败用例：按 failure_class 可复现触发三档失败（演示/测试专用）。

    Args:
        failure_class: not_found=查无此件；range_violation=数值越界；
            crash=未预期异常（原始文本不上报给客户端）
        note: 附加说明，原样进错误负载或服务端日志
    """
    if failure_class == "not_found":
        # 预期失败第一档：业务层错误码，负载形态与真实工具一致
        raise ToolError(error_payload(
            "SAMPLE_NOT_FOUND",
            f"查无此件: {note or '（未附说明）'}",
            retryable=False,
            hint="这是故意失败用例，负载形态仅供对照",
        ))
    if failure_class == "range_violation":
        # 预期失败第二档：可重试的校验类失败
        raise ToolError(error_payload(
            "VALUE_OUT_OF_RANGE",
            "这是故意失败用例：越界读数",
            retryable=True,
            hint="这是故意失败用例，负载形态仅供对照",
        ))
    # crash 档不抛 ToolError：SDK 把未预期异常包装成 generic message
    # （原文留在 server 侧日志，不进 content——避免内部细节外泄）
    raise RuntimeError(f"内部状态损坏: {note or '（未附说明）'}")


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


def raw_probe(label: str, method: str, params: dict, name: str | None = None) -> httpx2.Response:
    """发一发 2026-07-28 口径的裸 JSON-RPC 请求并打印 HTTP 层原貌。

    头部带 MCP-Protocol-Version 与 MCP-Method（ch10/ch11 实测口径）；
    name=None 时不带 mcp-name 头——name-bearing 方法缺头正是 STAGE-4
    要触发的协议层拒绝。读响应体必须带超时，防流不闭合挂死脚本。
    """
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        # tools/call 属 name-bearing 方法：mcp-name 头须与报文 name 逐字一致，
        # 缺头或不一致 server 以 -32020 拒绝（ch11 首跑实测）
        **({"mcp-name": name} if name is not None else {}),
    }
    with httpx2.Client(timeout=10.0) as http:
        response = http.post(f"http://{HOST}:{PORT}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)
        print(f"{label}> 状态码:", response.status_code)
        print(f"{label}> 响应体首 200 字:", response.text[:200])
        return response


def payload_of(result: object) -> dict:
    """从 isError=true 的 content 文本还原结构化错误负载。

    2.3.0 实测前缀形态是「Error executing tool {name}: {负载JSON}」，
    负载跟在首个「: 」之后（首跑探针实测）；只对带 JSON 负载的预期
    失败用本函数，校验层拒绝文本是多行 pydantic 报错，不适用。
    """
    text = result.content[0].text  # type: ignore[attr-defined]
    return json.loads(text.split(": ", 1)[1])


def wire_of(result: object) -> str:
    """把结果按 wire 别名（camelCase）序列化，看结构性字段的原貌。"""
    return json.dumps(result.model_dump(by_alias=True), ensure_ascii=False)  # type: ignore[attr-defined]


async def stage1_normal_path() -> None:
    """STAGE-1：正常路径对照——成功读数是判断错误分支的基线。"""
    print("=== STAGE-1 正常路径对照 ===")
    async with Client(f"http://{HOST}:{PORT}/mcp") as client:
        tools = await client.list_tools()
        print("TOOLS> 工具面:", ", ".join(t.name for t in tools.tools))
        result = await client.call_tool("query_sample", {"sample_code": "S-2024-0101"})
        print("OK> isError:", result.is_error)
        print("OK> structuredContent:", json.dumps(result.structured_content, ensure_ascii=False))
        print("OK> wire 原貌首 200 字:", wire_of(result)[:200])
        assert result.is_error is False
        assert result.structured_content is not None
        assert result.structured_content["sample_code"] == "S-2024-0101"
    print("OK> 判读: 成功结果 isError=false，业务字段 snake_case 装进 structuredContent")


async def stage2_error_branches() -> None:
    """STAGE-2：业务层错误分支——负载进 content 文本，入口校验拒非法枚举。"""
    print("=== STAGE-2 业务层错误分支 ===")
    async with Client(f"http://{HOST}:{PORT}/mcp") as client:
        # 未知编号：业务层预期失败，isError=true + 结构化负载
        result = await client.call_tool("query_sample", {"sample_code": "S-9999-9999"})
        print("NOTFOUND> isError:", result.is_error)
        print("NOTFOUND> content[0].text:", result.content[0].text)
        print("NOTFOUND> structuredContent:", result.structured_content)
        payload = payload_of(result)
        print("NOTFOUND> 负载还原:", json.dumps(payload, ensure_ascii=False))
        assert result.is_error is True
        assert result.structured_content is None, "2.3.0 实测：失败结果不带 structuredContent"
        assert payload["error_code"] == "SAMPLE_NOT_FOUND"
        assert payload["retryable"] is False
        # 测量值越界：可重试的校验类失败，负载带回合法区间
        result = await client.call_tool(
            "submit_test_result",
            {"sample_code": "S-2024-0301", "measured_value": 0.35, "conclusion": "不合格"},
        )
        print("RANGE> isError:", result.is_error)
        print("RANGE> content[0].text:", result.content[0].text)
        payload = payload_of(result)
        print("RANGE> 负载还原:", json.dumps(payload, ensure_ascii=False))
        assert result.is_error is True
        assert payload["error_code"] == "VALUE_OUT_OF_RANGE"
        assert payload["retryable"] is True
        assert payload["expected_range"] == [0.0, 0.1]
        # 枚举错值：入口校验层拒绝，message 列出合法取值，工具体未执行
        result = await client.call_tool(
            "submit_test_result",
            {"sample_code": "S-2024-0101", "measured_value": 42.5, "conclusion": "作废"},
        )
        print("ENUM> isError:", result.is_error)
        print("ENUM> content[0].text:", result.content[0].text)
        assert result.is_error is True
        assert "Input should be" in result.content[0].text, "校验层拒绝文本应列出合法枚举"
    print("ENUM> 判读: schema 写死的 Literal 枚举在入口拦下，错误消息自带纠正线索")


async def stage3_deliberate_fail() -> None:
    """STAGE-3：故意失败用例——三档失败逐档触发，失败文本逐字留档。"""
    print("=== STAGE-3 故意失败用例（deliberate_fail）===")
    async with Client(f"http://{HOST}:{PORT}/mcp") as client:
        # 档 1：预期失败（查无此件）——负载形态与真实工具一致
        result = await client.call_tool("deliberate_fail", {"failure_class": "not_found", "note": "演示触发"})
        print("D-NOTFOUND> isError:", result.is_error)
        print("D-NOTFOUND> content[0].text:", result.content[0].text)
        payload = payload_of(result)
        assert result.is_error is True
        assert payload["error_code"] == "SAMPLE_NOT_FOUND"
        # 档 2：预期失败（越界，可重试）
        result = await client.call_tool("deliberate_fail", {"failure_class": "range_violation"})
        print("D-RANGE> isError:", result.is_error)
        print("D-RANGE> content[0].text:", result.content[0].text)
        payload = payload_of(result)
        assert result.is_error is True
        assert payload["retryable"] is True
        # 档 3：crash 对照——原始文本不上报，client 只见 generic message
        result = await client.call_tool("deliberate_fail", {"failure_class": "crash", "note": "内部机密细节"})
        print("D-CRASH> isError:", result.is_error)
        print("D-CRASH> content[0].text:", result.content[0].text)
        assert result.is_error is True
        assert "内部机密细节" not in result.content[0].text, "crash 档原文必须不上报"
        assert result.content[0].text == "Error executing tool deliberate_fail"
    print("D-CRASH> 判读: 预期失败带负载可自恢复，crash 只报 generic——两层语义各自成立")


def stage4_protocol_layer() -> None:
    """STAGE-4：协议层对照——裸探针缺 mcp-name 头，得 JSON-RPC error 信封。"""
    print("=== STAGE-4 协议层对照（JSON-RPC error 信封）===")
    envelope = {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "raw-probe", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }
    resp = raw_probe(
        "RAW-NONAME", "tools/call",
        {"name": "query_sample", "arguments": {"sample_code": "S-2024-0101"}, "_meta": envelope},
        name=None,
    )
    body = resp.json()
    error = body.get("error")
    assert error is not None, "缺 mcp-name 头应得 error 信封而非 result"
    print("RAW-NONAME> error.code:", error["code"])
    print("RAW-NONAME> error.message:", error["message"][:120])
    assert error["code"] == -32020, "name-bearing 方法缺 mcp-name 头应得 -32020"
    print("RAW-NONAME> 判读: 协议层拒绝走 error 信封——与工具层 isError=true 的结果形态两分")


def stage5_shutdown(proc: subprocess.Popen) -> int:
    """STAGE-5：受控退出并验证端口释放（退出码不锁数值，Windows 实测为 3）。"""
    print("=== STAGE-5 受控退出 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    proc.wait(timeout=30)
    port_closed = wait_for_port(False, timeout_seconds=10.0)
    print("STAGE-5> 端口已释放:", port_closed)
    if not port_closed:
        return 1
    print("PASS> 正常路径 / 错误分支 / 故意失败用例 / 协议层对照 / 受控退出 全部通过")
    return 0


def run_serve(port: int) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    server.run(
        transport="streamable-http",
        host=HOST,
        port=port,
        streamable_http_path="/mcp",
    )


def run_orchestrate(port: int) -> int:
    """编排形态：启动 → 五段实验 → 受控退出（ch11 同款进程组纪律）。"""
    print("=== STAGE-0 启动实验 server（port=%d）===" % port)
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(port)],
        stdout=log,
        stderr=subprocess.STDOUT,
        # CTRL_BREAK 只能发给进程组：必须以独立进程组拉起（ch10/ch11 同款实测口径）
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        if not wait_for_port(True):
            print("FAIL> 端口 30s 未就绪")
            return 1
        print("STAGE-0> 端口", port, "就绪")
        asyncio.run(stage1_normal_path())
        asyncio.run(stage2_error_branches())
        asyncio.run(stage3_deliberate_fail())
        stage4_protocol_layer()
        return stage5_shutdown(proc)
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        if proc.poll() is None:
            proc.kill()
        log.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="第 12 章带错误分支的工具集实验")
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
