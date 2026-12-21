"""schema 好/烂对照实验：线上形态捕获 + 校验层实测 + 下游后果对照（第 12 章示例）。

运行方式（在 mcp-book 仓根）：
    .venv/Scripts/python.exe -X utf8 lab/ch12/schema_ab_exp/run_exp.py

实验设计（样本量与判据，一次运行全部断言）：
    参数批共 8 组——2 组合法 + 6 组错法，错法覆盖四类：枚举错值×2、
    类型错位×1、缺必填×1、编号格式×2。同一批参数分别过两版 wire
    schema（STAGE-2，jsonschema 4.26.0，Draft 2020-12 校验器）并分别
    真调两版工具（STAGE-3，SDK 内存通道）。
    判据：好 schema 精确拒绝全部 6 组错法、放行全部 2 组合法；烂
    schema 0 拦截（8 组全放行），其中错法组进业务层后给出「count=0」
    式假成功。任一断言失败退出码 1。

【降级申报——模型调用成功率对照未实测】
exec.json 原设计为「同一工具烂/好 schema 的模型调用成功率对照」（多轮
真实模型调用）。实测前置探明（2026-12-17）：mcp-book 仓 venv 仅有
mcp/mcp-types/httpx2，无任何模型接入 SDK；仓内先例 ch05 只有 Claude
Desktop / claude_code 的接入配置文件（交互式客户端，不可脚本化批量
计量），ch06 是 Inspector CLI（协议调试面，无模型决策回路）；SDK
Client 本身是纯协议层，不带模型。故本章不做模型调用成功率实测，
不杜撰任何成功率数据。降级路线：schema 形态静态对照（STAGE-1 线上
形态捕获）+ 校验层实测（STAGE-2/3 可复现拦截率读数）——拦截率是
模型调用成功率的入口侧可实测代理，模型侧读数留待具备模型接入的
环境补测。该申报与回执一并留档候主笔臂裁定。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    jsonschema>=4.20.0（mcp SDK 依赖族，venv 实装 4.26.0）
    python 3.10.11（mcp-book 仓 venv 实测）

实测回执：output/xr-know-027/_work/receipts/ch12-schema-ab-run.txt
"""

import asyncio
import json
import sys
from pathlib import Path

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# SDK server 侧对每次入口拒绝都打一行 INFO 日志（如 Tool ... rejected arguments），
# 内存通道下与实验读数同进程混排会把回执打乱；实验读数由各段自打印，压到 WARNING
import logging  # noqa: E402

logging.getLogger("mcp").setLevel(logging.WARNING)

# 直接跑本文件时 sys.path 只有 schema_ab_exp 自身，补仓根才能 import server_pair
sys.path.insert(0, str(Path(__file__).resolve().parent))

from jsonschema import Draft202012Validator  # noqa: E402  — sys.path 置底之后导入

from mcp import Client  # noqa: E402

from server_pair import server  # noqa: E402

GOOD = "query_test_record"  # 好 schema 版工具名
LEGACY = "query_record"  # 烂 schema 版工具名

# 对照参数批：8 组 = 2 合法 + 6 错法（四类错法），expected 是好 schema 应有的裁决
CASES = [
    ("V1-合法全量", {"sample_code": "S-2024-0101", "conclusion": "合格", "latest_only": True}, "pass"),
    ("V2-合法最小", {"sample_code": "S-2024-0101"}, "pass"),
    ("E1-枚举错值(杜撰值)", {"sample_code": "S-2024-0101", "conclusion": "作废"}, "reject"),
    ("E2-枚举错值(口径漂移)", {"sample_code": "S-2024-0101", "conclusion": "PASS"}, "reject"),
    ("E3-类型错位(布尔给了字符串)", {"sample_code": "S-2024-0101", "latest_only": "是"}, "reject"),
    ("E4-缺必填(编号缺席)", {}, "reject"),
    ("E5-编号格式(尾随空格)", {"sample_code": "S-2024-0101 "}, "reject"),
    ("E6-编号格式(小写前缀)", {"sample_code": "s-2024-0101"}, "reject"),
]


def stage1_wire_capture(schemas: dict) -> None:
    """STAGE-1：线上形态捕获——模型在 tools/list 里实际看到的两版 schema。"""
    print("=== STAGE-1 线上形态捕获（tools/list 的 wire 读数）===")
    async def capture() -> None:
        # Client 直接吃 MCPServer 实例：内存通道，不起端口不开子进程
        async with Client(server) as client:
            tools = await client.list_tools()
            for tool in tools.tools:
                print(f"--- {tool.name} ---")
                print(f"DESCRIPTION> {tool.description.splitlines()[0]}")
                print("INPUT_SCHEMA>", json.dumps(tool.input_schema, ensure_ascii=False))
                schemas[tool.name] = tool.input_schema

    asyncio.run(capture())
    good = schemas[GOOD]
    legacy = schemas[LEGACY]
    print("CAPTURE> 好 schema 约束点: pattern =", "pattern" in json.dumps(good),
          "/ enum =", "enum" in json.dumps(good),
          "/ required =", good.get("required"))
    print("CAPTURE> 烂 schema 约束点: required =", legacy.get("required", "（键缺席）"),
          "/ enum =", "enum" in json.dumps(legacy),
          "/ pattern =", "pattern" in json.dumps(legacy))
    print("CAPTURE> 判读: 两版差异全在 wire 上可见——模型未调用前就已处在不同的信息面")


def stage2_validation_ab(schemas: dict) -> dict:
    """STAGE-2：校验层 A/B 实测——同一批参数过两版 schema，逐组留裁决。"""
    print("=== STAGE-2 校验层 A/B（jsonschema Draft 2020-12，8 组参数批）===")
    good_validator = Draft202012Validator(schemas[GOOD])
    legacy_validator = Draft202012Validator(schemas[LEGACY])
    verdicts: dict = {"good": [], "legacy": []}
    for label, args, expected in CASES:
        # validate() 不合规抛 ValidationError：try 之外的路径即「放行」
        good_rejected = False
        good_reason = ""
        try:
            good_validator.validate(args)
        except Exception as exc:  # noqa: BLE001 — 校验器对每类不合规各抛各的异常，统一按拒绝计
            good_rejected = True
            good_reason = str(exc).splitlines()[0]
        legacy_rejected = False
        try:
            legacy_validator.validate(args)
        except Exception:  # noqa: BLE001 — 同上
            legacy_rejected = True
        verdicts["good"].append(good_rejected)
        verdicts["legacy"].append(legacy_rejected)
        print(f"{'REJECT' if good_rejected else 'PASS  '} | {label} | 好 schema={'拒' if verdicts['good'][-1] else '放'}"
              f" 烂 schema={'拒' if verdicts['legacy'][-1] else '放'}"
              + (f" | 拒因: {good_reason}" if good_rejected else ""))
    good_rejects = sum(verdicts["good"])
    legacy_rejects = sum(verdicts["legacy"])
    print(f"SCORE> 好 schema: 拒 {good_rejects}/8（6 错法全拦 + 2 合法全放）")
    print(f"SCORE> 烂 schema: 拒 {legacy_rejects}/8")
    for (label, _, expected), rejected in zip(CASES, verdicts["good"]):
        assert (not rejected) if expected == "pass" else rejected, f"好 schema 裁决与判据不符: {label}"
    assert legacy_rejects == 0, "烂 schema 应 0 拦截（8 组全放行）"
    print("SCORE> 判读: 错法在好 schema 入口全部有裁决与线索，烂 schema 一路绿灯")


def stage3_downstream(schemas: dict) -> None:
    """STAGE-3：下游后果对照——同一组错法参数真调两版工具，看失败落在哪层。"""
    print("=== STAGE-3 下游后果对照（SDK 真调用，内存通道）===")

    async def calls() -> None:
        async with Client(server) as client:
            # 基线：合法最小参数两版都成功，行为对齐读数
            good_ok = await client.call_tool(GOOD, CASES[1][1])
            legacy_ok = await client.call_tool(LEGACY, CASES[1][1])
            print("V2-基线> 好 schema isError:", good_ok.is_error,
                  "structuredContent:", json.dumps(good_ok.structured_content, ensure_ascii=False))
            print("V2-基线> 烂 schema isError:", legacy_ok.is_error,
                  "structuredContent:", json.dumps(legacy_ok.structured_content, ensure_ascii=False))
            assert good_ok.is_error is False and legacy_ok.is_error is False
            assert good_ok.structured_content["count"] == legacy_ok.structured_content["count"] == 2

            # E1 枚举错值：好 schema 在入口拦下（工具体未执行）
            good_e1 = await client.call_tool(GOOD, CASES[2][1])
            print("E1-好> isError:", good_e1.is_error)
            cite = next(line for line in good_e1.content[0].text.splitlines() if "Input should be" in line)
            print("E1-好> 拒因引文:", cite.strip())
            assert good_e1.is_error is True
            assert "Input should be" in good_e1.content[0].text

            # E1 烂 schema 版：垃圾入内，业务层给出 count=0 假成功
            legacy_e1 = await client.call_tool(LEGACY, CASES[2][1])
            print("E1-烂> isError:", legacy_e1.is_error,
                  "structuredContent:", json.dumps(legacy_e1.structured_content, ensure_ascii=False))
            assert legacy_e1.is_error is False, "烂 schema 放行后业务层不应报错——这正是假成功的形态"
            assert legacy_e1.structured_content["count"] == 0

            # E3 类型错位：烂 schema 版工具体靠字符串语义猜测蒙对一次
            legacy_e3 = await client.call_tool(LEGACY, CASES[4][1])
            print("E3-烂> isError:", legacy_e3.is_error,
                  "structuredContent:", json.dumps(legacy_e3.structured_content, ensure_ascii=False))
            assert legacy_e3.is_error is False
            assert legacy_e3.structured_content["count"] == 1, "「是」被猜测式映射后应命中最新一条"

    asyncio.run(calls())
    print("DOWNSTREAM> 判读: 同一组错法——好 schema 入口拒绝并给出合法取值，"
          "烂 schema 放行后在业务层变成一条 count=0 的假成功")
    print("DOWNSTREAM> 判读: 烂 schema 迫使工具体内置字符串语义猜测（server_pair.py "
          "_TRUE_TOKENS），猜对是运气，猜错不报错")


def main() -> int:
    print("=== schema 好/烂对照实验（降级路线：静态对照 + 校验层实测）===")
    print("DECL> 模型调用成功率对照未实测（无模型接入，申报见文件头）；"
          "本章独有素材=校验层拦截率对照实测读数")
    schemas: dict = {}
    stage1_wire_capture(schemas)
    assert GOOD in schemas and LEGACY in schemas, "两版工具都应在 tools/list 里可见"
    stage2_validation_ab(schemas)
    stage3_downstream(schemas)
    print("PASS> 线上形态捕获 / 校验层 A/B / 下游后果对照 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
