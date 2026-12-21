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