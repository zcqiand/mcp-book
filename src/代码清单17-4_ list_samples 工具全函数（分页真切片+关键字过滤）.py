@server.tool()
def list_samples(
    page: int = 1,
    page_size: int = 20,
    receipt_id: str | None = None,
    keyword: str | None = None,
    tenant_id: str = DEFAULT_TENANT,
) -> dict[str, object]:
    """按分页与关键字查询样品列表（真实库，samples 表）。

    Args:
        page: 页码，从 1 起
        page_size: 每页条数，1-50（工具层上限，防止无界结果撑爆上下文）
        receipt_id: 按委托单编号过滤（可选）
        keyword: 关键字，对样品编号/名称做不区分大小写的包含匹配（可选）
        tenant_id: 租户过滤（默认家族 dev 租户；真实部署应取自鉴权上下文）
    """
    # 非法参数态：schema 拦不住的值域规则在入口自查——非法取值要在工具体
    # 内拦下并给纠正线索，而不是放进去让 SQL 报一堆引擎原文
    if page < 1:
        raise ToolError(error_payload(
            "INVALID_ARGUMENT", f"page 必须 >= 1，收到 {page}",
            retryable=False, hint="页码从 1 起",
        ))
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ToolError(error_payload(
            "INVALID_ARGUMENT", f"page_size 必须在 1-{MAX_PAGE_SIZE}，收到 {page_size}",
            retryable=False, hint=f"需要更多结果请分页翻页（page 递增）",
        ))
    filters = [Samples.tenant_id == tenant_id]
    if receipt_id:
        filters.append(Samples.receipt_id == receipt_id)
    if keyword and keyword.strip():
        # 大小写不敏感包含匹配（lower contains）：与 impl samples_list_samples
        # 语义对齐；or_ 作用在编号或名称任一命中
        kw = keyword.strip().lower()
        filters.append(or_(
            func.lower(Samples.sample_code).contains(kw),
            func.lower(Samples.sample_name).contains(kw),
        ))
    try:
        with SessionLocal() as session:
            stmt = select(Samples).where(*filters).order_by(
                Samples.created_at.desc(), Samples.sample_code
            )
            total = session.scalar(select(func.count()).select_from(Samples).where(*filters))
            rows = session.scalars(
                stmt.limit(page_size).offset((page - 1) * page_size)
            ).all()
    except OperationalError as exc:
        raise _db_guard(exc, "连接") from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "查询") from exc
    # 排序键与 impl 逐字对齐（created_at DESC, sample_code）；分页在 SQL 层
    # 真切片——这是对仓内列表端点「仅回显不切片」的有意偏离（工具结果进
    # 模型上下文，无界返回是事故面），边界差异在正文明示
    return {"items": [_sample_row(r) for r in rows], "page": page, "page_size": page_size, "total": total}