def _summary_rows(session, tenant: str, category: str, date_from: str = "", date_to: str = "") -> list:
    """summary_impl._summary_rows 逐格镜像：tenant 等值 + 类别/日期界 + 排序。

    日期界空串=无界（实码 null→"" 口径）；commission_date 是 Text 列，
    字典序即日期序；排序键 summary 专用（commission_date DESC +
    commission_code），不是 receipts list 的 updated_at DESC。
    """
    q = session.query(SampleReceipts).filter(SampleReceipts.tenant_id == tenant)
    if category != _CATEGORY_ALL:
        q = q.filter(SampleReceipts.category_code == category)
    if date_from != "":
        q = q.filter(SampleReceipts.commission_date >= date_from)
    if date_to != "":
        q = q.filter(SampleReceipts.commission_date <= date_to)
    return list(
        q.order_by(SampleReceipts.commission_date.desc(), SampleReceipts.commission_code).all()
    )


def _render_row(r) -> dict[str, str]:
    """renderRow 镜像（键面 snake_case）：六键全 str、null→""。

    result/flow_status 取 wire 值原样下发，不做码表翻译——翻译是展示层
    的事，统计资源只搬运库内事实。
    """
    return {
        "commission_code": r.commission_code or "",
        "category_code": r.category_code or "",
        "project_name": r.project_name or "",
        "flow_status": r.flow_status or "",
        "result": r.result or "",
        "report_code": r.report_code or "",
    }


def _material_of(category_code: str | None, summary_name_by_code: dict[str, str]) -> str | None:
    """summary_impl._material_of 逐格镜像：码表全量预载后内存匹配。

    逐条查库是 N+1，冻结实码注释明令禁止回退——所以字典一次全查，
    内存里按关键词首命中定材料。
    """
    if category_code is None:
        return None
    summary_name = summary_name_by_code.get(category_code, "")
    for material, keywords in _MATERIAL_KEYWORDS:
        for keyword in keywords:
            if keyword in summary_name:
                return material
    return None


def _rate(passed: int, total: int) -> float:
    """Math.round(pass/total*1000)/1000.0 半上镜像（floor(x+0.5)）。

    不用 Python 内建 round：那是银行家舍入（round(0.5)=0），与家族
    Java 侧 Math.round 语义在 .5 边界上相反——合格率差一格就是口径分叉。
    """
    if total <= 0:
        return 0.0
    return math.floor(passed / total * 1000 + 0.5) / 1000.0