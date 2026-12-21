"""演示工具：接入错误码单一定义面 + 结构化日志的样品查询（第 20 章示例）。

瘦版来源：lab/ch17/tools_sample_query.py 的 list_samples/get_sample 两个读
工具——工具面、会话三件套、隔离语义逐行同构，本章不复制写工具（ch18
写面已收编进码表，读面够演练）。ch17 原件不动。

本章新增的两条接线（相对 ch17 的全部差异）：
- 错误码不再手写字面量：改 import lab/ch20/error_codes.py 的码表，
  retryable/hint 由码表供默认值（消除 ch17/18 双处漂移面）；
- 每次调用落结构化日志（时间/工具名/错误码/租户/耗时/结果态），
  DB_UNAVAILABLE 一发额外带 sanitized 连接目标（host:port/dbname，
  脱密码）——演练第三击靠这个字段从日志定位根因。

运行前置（在 mcp-book 仓根）：
    1. 案例仓 lab-management-system-fastapi（tag v0.1.6-20261210）src 已进
       PYTHONPATH（本文件 import 的就是这套实码）；
    2. env DATABASE_URL 指向可连的 PostgreSQL（fail-fast，禁默认值兜底）；
    3. env LAB_CH20_LOG_FILE 指定日志文件（fail-fast：演练要求日志落盘
       路径确定，禁隐式默认路径——排障现场找不到日志等于白记）。
运行方式：
    .venv/Scripts/python.exe lab/ch20/tools_sample_query_log.py
stdio 传输下本文件自身不产生 stdout 输出；用 lab/ch20/_work/drill_run.py
拉起验证（本章演练三连击）。

依赖版本（version-lock.json 冻结口径）：
    mcp==2.3.0（spec revision 2026-07-28）/ SQLAlchemy 2.1.1 / python 3.11
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0
import json
import os
import time
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import create_engine, func, or_, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from lab_management_system_fastapi.entities import Samples
from lab_management_system_fastapi.impl.config import normalize_database_url
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# 同包直import（lab/ch20 下两文件同目录，cd 到 mcp-book 仓根跑时
# 以文件所在目录为 sys.path 入口之一，error_codes/logging_setup 可直接进）
import logging_setup
from error_codes import error_payload

# env fail-fast（家族硬规则）：日志路径与连接串都禁默认值兜底——
# 连接串错环境、日志落错盘，都是排障时最难查的那类「工具没坏，现场没留」
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("env DATABASE_URL required（禁默认值兜底）")
LOG_FILE = os.environ.get("LAB_CH20_LOG_FILE", "")
if not LOG_FILE:
    raise RuntimeError("env LAB_CH20_LOG_FILE required（禁默认值兜底）")

log = logging_setup.setup_tool_logger(LOG_FILE)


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


def build_session_factory(database_url: str) -> sessionmaker:
    """家族会话三件套（app.py create_app 逐行同构）：方言归一 + 预检 + 不过期。"""
    engine = create_engine(normalize_database_url(database_url), pool_pre_ping=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


SessionLocal = build_session_factory(DATABASE_URL)

DEFAULT_TENANT = "TENANT-001"  # 家族 dev 默认租户（LAB_SAAS_DEFAULT_TENANT_ID 同源）
MAX_PAGE_SIZE = 50  # 工具结果进模型上下文，无界列表是事故面（ch17 口径）

server = MCPServer(name="lab-sample-query-log")


def _log_call(tool: str, tenant: str, elapsed_ms: float, error_code: str, message: str) -> None:
    """一发工具调用的收口日志：成功失败共用一条结构化字段链。"""
    entry = logging_setup.tool_call_entry(
        tool=tool, tenant=tenant, elapsed_ms=elapsed_ms,
        result="fail" if error_code != "-" else "ok",
        error_code=error_code, message=message,
    )
    log.info(entry) if error_code == "-" else log.warning(entry)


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


def _sample_row(row: Samples) -> dict[str, object]:
    """实体行 → 业务字典（列名原样 snake_case，ch17 同款收窄）。"""
    return {
        "id": row.id,
        "sample_code": row.sample_code,
        "sample_name": row.sample_name,
        "grade": row.grade,
        "receipt_id": row.receipt_id,
        "created_at": row.created_at,
    }


@server.tool()
def list_samples(
    page: int = 1,
    page_size: int = 20,
    keyword: str | None = None,
    tenant_id: str = DEFAULT_TENANT,
) -> dict[str, object]:
    """按分页与关键字查询样品台账（真实库，samples 表；ch20 瘦版）。

    Args:
        page: 页码，从 1 起
        page_size: 每页条数，1-50（工具层上限，防止无界结果撑爆上下文）
        keyword: 关键字，对样品编号/名称做不区分大小写的包含匹配（可选）
        tenant_id: 租户过滤（默认家族 dev 租户）
    """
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
        filters = [Samples.tenant_id == tenant_id]
        if keyword and keyword.strip():
            # 大小写不敏感包含匹配：与 impl samples_list_samples 语义对齐（ch17 同款）
            kw = keyword.strip().lower()
            filters.append(or_(
                func.lower(Samples.sample_code).contains(kw),
                func.lower(Samples.sample_name).contains(kw),
            ))
        with SessionLocal() as session:
            total = session.scalar(select(func.count()).select_from(Samples).where(*filters))
            rows = session.scalars(
                select(Samples).where(*filters)
                .order_by(Samples.created_at.desc(), Samples.sample_code)
                .limit(page_size).offset((page - 1) * page_size)
            ).all()
    except ToolError as exc:
        # 工具自查拦截（INVALID_ARGUMENT 等）：错码在 payload 里，取出来进日志
        code = json.loads(str(exc))["error_code"]
        _log_call("list_samples", tenant_id, (time.perf_counter() - t0) * 1000, code, "")
        raise
    except OperationalError as exc:
        raise _db_guard(exc, "连接", tenant_id, (time.perf_counter() - t0) * 1000) from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "查询", tenant_id, (time.perf_counter() - t0) * 1000) from exc
    _log_call("list_samples", tenant_id, (time.perf_counter() - t0) * 1000, "-", f"rows={len(rows)} total={total}")
    return {"items": [_sample_row(r) for r in rows], "page": page, "page_size": page_size, "total": total}


@server.tool()
def get_sample(sample_id: str, tenant_id: str = DEFAULT_TENANT) -> dict[str, object]:
    """按主键查样品详情（真实库；ch20 瘦版：不带委托单面）。

    Args:
        sample_id: 样品主键（samples.id）
        tenant_id: 租户过滤（默认家族 dev 租户）
    """
    t0 = time.perf_counter()
    try:
        if not sample_id.strip():
            # 空串在 schema 层是合法 str：值域规则仍需工具自查（ch17 同款）
            raise ToolError(error_payload(
                "INVALID_ARGUMENT", "sample_id 不能为空",
                hint="先用 list_samples 取有效样品主键",
            ))
        with SessionLocal() as session:
            row = session.get(Samples, sample_id)
            if row is None or row.tenant_id != tenant_id:
                # 他人租户行同样按 miss 处理（impl _scoped_row 镜像，隔离语义）
                raise ToolError(error_payload(
                    "SAMPLE_NOT_FOUND", f"样品不存在: {sample_id}",
                    hint="先用 list_samples 按关键字定位有效编号",
                ))
    except ToolError as exc:
        code = json.loads(str(exc))["error_code"]
        _log_call("get_sample", tenant_id, (time.perf_counter() - t0) * 1000, code, f"sample_id={sample_id}")
        raise
    except OperationalError as exc:
        raise _db_guard(exc, "连接", tenant_id, (time.perf_counter() - t0) * 1000) from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "查询", tenant_id, (time.perf_counter() - t0) * 1000) from exc
    _log_call("get_sample", tenant_id, (time.perf_counter() - t0) * 1000, "-", f"sample_id={sample_id}")
    return _sample_row(row)


if __name__ == "__main__":
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起（ch6/ch17 同款入口）
    server.run(transport="stdio")
