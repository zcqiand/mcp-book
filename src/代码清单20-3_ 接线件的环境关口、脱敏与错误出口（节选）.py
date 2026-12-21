# env fail-fast（家族硬规则）：日志路径与连接串都禁默认值兜底——
# 连接串错环境、日志落错盘，都是排障时最难查的那类「工具没坏，现场没留」
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("env DATABASE_URL required（禁默认值兜底）")
LOG_FILE = os.environ.get("LAB_CH20_LOG_FILE", "")
if not LOG_FILE:
    raise RuntimeError("env LAB_CH20_LOG_FILE required（禁默认值兜底）")


log = logging_setup.setup_tool_logger(LOG_FILE)

# （中略：会话三件套与 server 构造，第 17 章清单 17-3 同款）

def sanitize_url(database_url: str) -> str:
    """连接串脱敏：只留 scheme://host:port/dbname，密码不出现在任何日志。

    为什么在工具层做：DATABASE_URL 整串含 postgres:postgres，进了日志
    就是凭据泄漏面；排障只需要「连的是哪个库」这一个事实。
    """
    parts = urlsplit(database_url)
    return urlunsplit((parts.scheme, f"{parts.hostname}:{parts.port}", parts.path, "", ""))


DB_TARGET = sanitize_url(normalize_database_url(DATABASE_URL))

# server 启动即落一条现场基线：排障第一问「这个进程连的是谁」，
# 答案必须在进程第一条日志里，而不是等第一发失败才暴露
log.info(logging_setup.tool_call_entry(
    tool="server_start", tenant="-", elapsed_ms=0.0, result="ok",
    message=f"db={DB_TARGET} pid={os.getpid()}",
))

# （中略：list_samples/get_sample 工具面与查询主体，第 17 章同构）

def _db_guard(exc: SQLAlchemyError, op: str, tenant: str, elapsed_ms: float) -> ToolError:
    """数据库三态之一：连接/查询失败 → DB_UNAVAILABLE（可重试，码表供参）。

    失败现场多带一个 db=<脱敏连接目标>：演练第二击的排障链路就是
    「日志里 error_code=DB_UNAVAILABLE + db=…drill_missing」→ 读出
    连接目标库不存在 → 改连接串 → 复跑成功——没有这个字段，
    日志只能告诉你「库不可达」，告诉你不了「连的是哪个不存在的库」。
    """
    _log_call("db_op", tenant, elapsed_ms, "DB_UNAVAILABLE", f"db={DB_TARGET} op={op}")
    return ToolError(error_payload(
        "DB_UNAVAILABLE",
        f"数据库{op}失败: {type(exc).__name__}: {exc}",
        hint="检查 DATABASE_URL 与数据库可达性后重试",
    ))

# （中略：以下为 list_samples 参数自查段）

    t0 = time.perf_counter()
    try:
        if page < 1:
            raise ToolError(error_payload(
                "INVALID_ARGUMENT", f"page 必须 >= 1，收到 {page}",
                hint="页码从 1 起",
            ))
        if not 1 <= page_size <= MAX_PAGE_SIZE:
            raise ToolError(error_payload(
                "INVALID_ARGUMENT", f"page_size 必须在 1-{MAX_PAGE_SIZE}，收到 {page_size}",
                hint="需要更多结果请分页翻页（page 递增）",
            ))

# （中略：关键字过滤与 SQL 查询段，第 17 章同款）