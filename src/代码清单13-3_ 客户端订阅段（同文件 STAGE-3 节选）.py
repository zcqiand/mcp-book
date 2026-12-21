    async with Client(MAIN_URL) as client:
        # listen 是 2026-07-28 口径的资源级订阅入口：进入时等 server 确认
        # honored 子集，之后该 URI 的更新事件沿订阅流自动推送
        async with client.listen(resource_subscriptions=["reports://weekly/2026-W51"]) as sub:
            result = await client.call_tool(
                "submit_weekly_report",
                {"week_id": "2026-W51", "summary": "本周收到样品 45 件，完成检测 45 件，合格率 100%，积压 0 件。"},
            )
            print("S3> 提交已入库 isError:", result.is_error)
            event = await asyncio.wait_for(sub.__anext__(), timeout=10.0)
            print("S3> 事件类型:", type(event).__name__, "| uri:", event.uri)
            assert type(event).__name__ == "ResourceUpdated", "应收到 ResourceUpdated 事件"
            assert event.uri == "reports://weekly/2026-W51", "事件应指向被更新的周报 URI"