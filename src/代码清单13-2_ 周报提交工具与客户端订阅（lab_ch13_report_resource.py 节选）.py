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