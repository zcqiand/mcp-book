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