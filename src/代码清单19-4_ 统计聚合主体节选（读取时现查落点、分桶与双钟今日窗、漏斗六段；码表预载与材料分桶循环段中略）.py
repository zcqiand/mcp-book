def _dashboard_payload(tenant: str) -> dict[str, object]:
    """getDashboardStats 全量镜像（I03/I04 扩展段），返回 snake_case 载荷。

    读取时现查：每次调用开新会话，统计数是「这一刻」的库态，不是
    server 启动时的快照。统计域是委托单（SampleReceipts）——检测记录
    （test_records）不进任何一项指标，这是冻结实码的口径边界。
    """
    today_utc = _now_iso()[:10]  # 与 summary_impl datetime.now(UTC).date().isoformat() 同钟同值
    today_local = date.today().isoformat()
    with SessionLocal() as session:
        receipts = _summary_rows(session, tenant, _CATEGORY_ALL)
        # filter(tenantId, "", null).size() 镜像 = tenant 全计数（无类别/日期界）
        contract_count = session.query(Contracts).filter(Contracts.tenant_id == tenant).count()
        sample_count = session.query(Samples).filter(Samples.tenant_id == tenant).count()

        def n(*stages: str) -> int:
            # 分桶按 flow_status 白名单点数（实码 sum(...) in stages 同构），
            # 不用 GROUP BY：六桶映射有交叉（data_entry 拆 testing/reporting），
            # 内存一遍循环比六条 SQL 更贴近实码形态
            return sum(1 for r in receipts if r.flow_status in stages)

        draft = n("receiving", "task_assignment", "data_entry")
        reviewing = n("review", "approval")
        issued = n("issuance", "archived")
        pending = n("task_assignment", "data_entry", "review")

        # todayTestCount：created_at 或 test_start_date 以「今日」为前缀。
        # 双钟口径（2026-12-10 时区窗翻案镜像）：created_at 存 UTC ISO 配
        # UTC 今日；test_start_date 是用户录入的业务日历日配本机今日。
        # 修前两串都配本机今日，+0800 机器 00:00-08:00 窗内 created_at 桶必漏计
        today_test_count = sum(
            1
            for r in receipts
            if (r.created_at or "").startswith(today_utc)
            or (r.test_start_date or "").startswith(today_local)
        )

# （中略：码表全量预载与材料合格率分桶循环未录，镜像逻辑见清单 19-3 与 19.3 节观察点）

        return {
            "contract_count": int(contract_count),
            "sample_count": int(sample_count),
            "receipt_count": len(receipts),
            "report_count_by_status": {"draft": draft, "reviewing": reviewing, "issued": issued},
            "pending_task_count": pending,
            "today_test_count": today_test_count,
            "qualified_rate_by_material": {
                material: {"total": mat_total[material], "pass": mat_pass[material],
                           "rate": _rate(mat_pass[material], mat_total[material])}
                for material in ("concrete", "rebar", "sand")
            },
            "report_output_by_status": {
                # generated=reportCode 非空（含已生成未签发）；pending=reviewing 桶；
                # issued=issuance+archived 桶（实码三行镜像）
                "generated": sum(1 for r in receipts if r.report_code is not None),
                "pending": reviewing,
                "issued": issued,
            },
            "funnel_by_stage": {
                "pending_collect": n("receiving"),
                "received": n("task_assignment"),
                "testing": sum(1 for r in receipts
                               if r.flow_status == "data_entry" and r.report_code is None),
                "reporting": sum(1 for r in receipts
                                 if r.flow_status == "data_entry" and r.report_code is not None),
                "reviewing": reviewing,
                "issued": issued,
            },
        }