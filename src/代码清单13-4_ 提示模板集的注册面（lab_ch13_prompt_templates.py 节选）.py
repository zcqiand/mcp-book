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