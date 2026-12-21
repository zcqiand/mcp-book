def error_payload(error_code: str, message: str, retryable: bool, hint: str, **extra: object) -> str:
    """结构化错误负载 → JSON 文本（第 12 章实测形态：负载只能进 message 文本）。

    2.3.0 实测 isError=true 的结果不带 structuredContent，content 文本是
    模型唯一能读到的失败说明——按码分支（不按文本匹配）的前提是
    同一类业务错误全仓一个 error_code，字段名保持业务侧 snake_case。
    """
    body = {"error_code": error_code, "message": message, "retryable": retryable, "hint": hint, **extra}
    return json.dumps(body, ensure_ascii=False)


def _db_guard(exc: SQLAlchemyError, op: str) -> ToolError:
    """数据库三态之一：连接/查询失败 → DB_UNAVAILABLE（可重试）。

    写域沿用第 17 章同款三态基座：环境故障是可重试态，与业务拒绝
    （retryable=false）分流，模型才知道该重试还是该改参数。
    """
    return ToolError(error_payload(
        "DB_UNAVAILABLE",
        f"数据库{op}失败: {type(exc).__name__}: {exc}",
        retryable=True,
        hint="检查 DATABASE_URL 与数据库可达性后重试",
    ))


def _record_row(row: TestRecords) -> dict[str, object]:
    """实体行 → 业务字典（列名原样 snake_case，双轨口径：结构性字段归协议）。"""
    return {
        "id": row.id,
        "sample_id": row.sample_id,
        "parameter_code": row.parameter_code,
        "standard_code": row.standard_code,
        "requirement_code": row.requirement_code,
        "requirement": row.requirement,
        "result": row.result,
        "verdict": row.verdict,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _reject(error_code: str, message: str, hint: str, **extra: object) -> ToolError:
    """业务拒绝态统一出口：retryable 一律 false——参数不改，重试必然再拒。"""
    return ToolError(error_payload(error_code, message, retryable=False, hint=hint, **extra))