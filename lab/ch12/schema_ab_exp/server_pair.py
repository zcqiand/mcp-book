# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API）
"""同一工具的好/烂两版 schema：注册面差异全部写在类型注解与 docstring 里。

两个工具的业务逻辑同源（同一份检测记录、同一段过滤逻辑），唯一变量是
参数面的 schema 形态——这正是对照实验要锁住的单变量：
- query_test_record（好）：Annotated+Field(pattern) 钉编号格式，
  Literal 钉枚举，bool 钉布尔，无默认值即必填；
- query_record（烂）：三个参数全带空串默认值（required 清空）、
  结论与开关退化为 str / object（枚举与类型约束全丢）。

烂版的 latest_only 用 object 注解不是偷懒的写法，而是烂得有代表性的
写法：类型不钉死，模型就必须猜「是 / true / True / 1 哪个算开」，
这份猜测成本被原样转移进了工具体（见该工具内的字符串语义映射）。

本文件的数据是模块内写死的演示数据，与 lab/ch12/toolset_errors.py
同源（同样挂在三个实验室下），复制后可直接运行。
"""

from typing import Annotated, Literal

from pydantic import Field

from mcp.server import MCPServer

# 检测记录演示数据：同一样品可有多条记录（S-2024-0101 两条），latest_only
# 的「只看最新一条」语义才有可对照的读数
RECORDS = [
    {"record_id": "REC-001", "sample_code": "S-2024-0101", "item": "混凝土抗压强度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-002", "sample_code": "S-2024-0101", "item": "混凝土抗压强度", "conclusion": "不合格"},  # 演示数据
    {"record_id": "REC-003", "sample_code": "S-2024-0201", "item": "钢筋拉伸强度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-004", "sample_code": "S-2024-0301", "item": "室内空气甲醛浓度", "conclusion": "合格"},  # 演示数据
]

server = MCPServer(name="schema-ab")


def _filter_records(sample_code: str, conclusion: str, latest_only: bool) -> list[dict[str, object]]:
    """两版工具共用的过滤逻辑：先按编号，再按结论，最后按「只看最新」截断。

    抽成共用函数的目的：把业务逻辑从对照变量里剥出去，保证两版工具
    行为差异只能来自 schema 面，而不是两份手写体各自引入的 bug。
    """
    matched = [r for r in RECORDS if r["sample_code"] == sample_code]
    if conclusion:
        matched = [r for r in matched if r["conclusion"] == conclusion]
    if latest_only and matched:
        matched = matched[-1:]
    return matched


@server.tool()
def query_test_record(
    sample_code: Annotated[str, Field(pattern=r"^S-\d{4}-\d{4}$")],
    conclusion: Literal["合格", "不合格"] | None = None,
    latest_only: bool = False,
) -> dict[str, object]:
    """按样品编号查询检测记录，可按结论筛选、可只看最新一条。

    Args:
        sample_code: 样品编号，S-YYYY-NNNN 形态（如 S-2024-0101）
        conclusion: 检验结论筛选，只允许「合格」或「不合格」，不传则不过滤
        latest_only: 只返回最新一条记录，默认 false
    """
    records = _filter_records(sample_code, conclusion or "", latest_only)
    return {"count": len(records), "records": records}


# 布尔开关注解为 object 且默认空串：schema 上没有任何类型与取值约束，
# 「开/关」的语义只能由工具体自己对传入值做猜测式判断
_TRUE_TOKENS = {"是", "true", "True", "1", "y", "Y"}


@server.tool()
def query_record(
    sample_code: str = "",
    conclusion: str = "",
    latest_only: object = "",
) -> dict[str, object]:
    """查询检测记录。"""
    # 烂 schema 的代价落在工具体里：latest_only 可能来的是布尔、中文字符串、
    # 英文字符串甚至数字，工具体只能枚举猜测——猜错不报错，直接给出错答案
    if isinstance(latest_only, bool):
        want_latest = latest_only
    else:
        want_latest = str(latest_only) in _TRUE_TOKENS
    records = _filter_records(sample_code, conclusion, want_latest)
    return {"count": len(records), "records": records}
