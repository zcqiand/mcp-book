@server.tool()
def get_sample(sample_id: str, tenant_id: str = DEFAULT_TENANT) -> dict[str, object]:
    """按主键查样品详情（真实库，含所属委托单的流转状态）。

    Args:
        sample_id: 样品主键（samples.id）
        tenant_id: 租户过滤（默认家族 dev 租户）
    """
    if not sample_id.strip():
        # 空串在 schema 层是合法 str：值域规则仍需工具自查，直接给可恢复线索
        raise ToolError(error_payload(
            "INVALID_ARGUMENT", "sample_id 不能为空",
            retryable=False, hint="先用 list_samples 取有效样品主键",
        ))
    try:
        with SessionLocal() as session:
            row = session.get(Samples, sample_id)
            if row is None or row.tenant_id != tenant_id:
                # 查无记录态：他人租户行同样按 miss 处理（impl _scoped_row 镜像，
                # 不向外确认「存在但不属于你」——隔离语义）
                raise ToolError(error_payload(
                    "SAMPLE_NOT_FOUND", f"样品不存在: {sample_id}",
                    retryable=False, hint="先用 list_samples 按关键字定位有效编号",
                ))
            # 复用实码 relationship（row.receipt）拿委托单面：不写第二套 JOIN、
            # 不重定义实体——实体变了这条链自动跟着变
            receipt = row.receipt
            result = _sample_row(row)
            result["receipt"] = {
                "commission_code": receipt.commission_code,
                "flow_status": receipt.flow_status,
                "category_code": receipt.category_code,
                "commission_date": receipt.commission_date,
            } if receipt is not None else None
            return result
    except OperationalError as exc:
        raise _db_guard(exc, "连接") from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "查询") from exc