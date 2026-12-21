def _summary_rows(ctx: Any, tenant: str, category: str, date_from: str, date_to: str) -> list[Any]:
    """SampleReceiptRepository.summary native SQL 镜像（tenant 等值 + 类别/日期界 + 排序）。"""
    q = ctx.session.query(SampleReceipts).filter(SampleReceipts.tenant_id == tenant)
    if category != _CATEGORY_ALL:
        q = q.filter(SampleReceipts.category_code == category)
    if date_from != "":
        q = q.filter(SampleReceipts.commission_date >= date_from)
    if date_to != "":
        q = q.filter(SampleReceipts.commission_date <= date_to)
    return list(
        q.order_by(SampleReceipts.commission_date.desc(), SampleReceipts.commission_code).all()
    )


def _render_row(r: Any) -> dict[str, str]:
    """renderRow 镜像：六键全 str、null→""（LinkedHashMap 键序=列序）。"""
    return {
        "commissionCode": r.commission_code or "",
        "categoryCode": r.category_code or "",
        "projectName": r.project_name or "",
        "flowStatus": r.flow_status or "",
        "result": r.result or "",
        "reportCode": r.report_code or "",
    }


def _material_of(category_code: str | None, summary_name_by_code: dict[str, str]) -> str | None:
    """码表全量预载后内存匹配（逐条查库是 N+1，springboot 注释明令禁止回退）。"""
    if category_code is None:
        return None
    summary_name = summary_name_by_code.get(category_code, "")
    for material, keywords in _MATERIAL_KEYWORDS:
        for keyword in keywords:
            if keyword in summary_name:
                return material
    return None


def _rate(passed: int, total: int) -> float:
    """Math.round(pass/total*1000)/1000.0 半上镜像（floor(x+0.5)，非 Python 银行家）。"""
    if total <= 0:
        return 0.0
    return math.floor(passed / total * 1000 + 0.5) / 1000.0


# （中略：_mqr 助手与 SummaryApiImpl 两端点方法未录，见冻结 tag 实码；返回的
# SummaryData 与 DashboardStats 为 API 响应模型 DTO，非 ORM 实体）

        # todayTestCount：created_at 或 test_start_date 以「今日」为前缀。
        # 比较基准与渲染同钟（rails summary 翻案同族，1.B⑯ 批顺带核查 2026-12-10）：
        # created_at 存 UTC ISO（now_iso）→ 配 UTC 今日；test_start_date 是用户录入的
        # 业务日历日 → 配本机今日。修前两串都配本机 date.today()，+0800 机器
        # 00:00-08:00 窗内 created_at 桶必漏计（窗内红例在册）。
        today_utc = datetime.datetime.now(datetime.UTC).date().isoformat()
        today_local = datetime.date.today().isoformat()
        today_test_count = sum(
            1
            for r in receipts
            if (r.created_at or "").startswith(today_utc)
            or (r.test_start_date or "").startswith(today_local)
        )