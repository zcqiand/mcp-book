"""第一批真实库工具：样品查询 tools（第 17 章示例）。

工具面按第 16 章边界设计表收紧：只暴露样品域两个读端点对应的工具——
- list_samples  ← E102 GET /api/samples（分页 + 关键字列表查询）
- get_sample    ← E104 GET /api/samples/{id}（详情查询）
E103/E105/E106/E107 四个写端点一概不做工具（写面归还给 HTTP API）。

「复用仓内还是另起」的答案落在 import 链上：
- 实体：import 冻结 tag 实码 lab_management_system_fastapi.entities 的
  Samples/SampleReceipts，禁另起 ORM、禁重定义实体列——表结构变了工具跟着变；
- 会话：复用家族三件套（impl/config.normalize_database_url 方言归一 +
  pool_pre_ping 空闲断连自愈 + sessionmaker(expire_on_commit=False)），
  与组合根 app.py create_app 逐行同构；
- 不复用的部分：impl 层 session 挂在 FastAPI 请求上下文（RequestContext），
  MCP 工具没有请求对象，故逐工具一 session，与家族「每请求一 session」同构。

运行前置（在 mcp-book 仓根）：
    1. 案例仓 lab-management-system-fastapi（tag v0.1.6-20261210）已检出，
       其 src 目录已加入 PYTHONPATH（工具 import 的就是这套实码）；
    2. env DATABASE_URL 指向可连的 PostgreSQL（fail-fast，禁默认值兜底）。
运行方式：
    .venv/Scripts/python.exe lab/ch17/tools_sample_query.py
stdio 传输下本文件自身不产生输出——server 的「输出」就是协议报文，
直接手跑只会挂住等客户端；用 lab/ch17/_work/query_run.py 拉起验证。

依赖版本（version-lock.json 冻结口径）：
    mcp==2.3.0（spec revision 2026-07-28）/ SQLAlchemy 2.1.1 / python 3.11
实测回执：output/xr-know-027/_work/receipts/ch17-query-run.txt
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import json
import os

from sqlalchemy import create_engine, func, or_, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from lab_management_system_fastapi.entities import SampleReceipts, Samples
from lab_management_system_fastapi.impl.config import normalize_database_url
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# env fail-fast（家族硬规则，impl/config.py 同款口径）：连不上库的工具
# 宁可启动即红，也不带默认连接串静默挂到错误环境上
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("env DATABASE_URL required（禁默认值兜底）")


def build_session_factory(database_url: str) -> sessionmaker:
    """家族会话三件套（app.py create_app 逐行同构）：方言归一 + 预检 + 不过期。

    为什么照抄而不是重写：pool_pre_ping 解决连接池里的连接被 PG 掐掉后
    首查必炸的问题（工具进程一挂一整天，空闲断连是常态）；
    expire_on_commit=False 让读工具拿到的是已加载的值，不依赖提交后再刷新。
    """
    engine = create_engine(normalize_database_url(database_url), pool_pre_ping=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


SessionLocal = build_session_factory(DATABASE_URL)

# 家族 dev 默认租户（LAB_SAAS_DEFAULT_TENANT_ID 同源）。第 17 章工具层还没有
# 鉴权上下文（token 面在第 14 章，本章 stdio 传输未接线），先以显式参数占位：真实部署应从凭证取租户，
# 参数仅留给跨租户运维查询
DEFAULT_TENANT = "TENANT-001"

# 单页上限：工具结果直接进模型上下文，无界列表会一次吃掉全部窗口；
# 一次返回的行数远超 HTTP API（列表端点仅回显分页不切片），上限在工具层收紧
MAX_PAGE_SIZE = 50

server = MCPServer(name="lab-sample-query")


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

    连接失败不是业务错误而是环境故障：pool_pre_ping 已在拿连接时试过重连，
    仍失败说明库真的不可达——retryable=true 让模型稍后重试而不是放弃任务。
    message 带异常类名不带堆栈：够定位，不泄内部细节（ch12 crash 档口径）。
    """
    return ToolError(error_payload(
        "DB_UNAVAILABLE",
        f"数据库{op}失败: {type(exc).__name__}: {exc}",
        retryable=True,
        hint="检查 DATABASE_URL 与数据库可达性后重试",
    ))


def _sample_row(row: Samples) -> dict[str, object]:
    """实体行 → 业务字典（列名原样 snake_case，双轨口径：结构性字段归协议）。"""
    return {
        "id": row.id,
        "sample_code": row.sample_code,
        "sample_name": row.sample_name,
        "specification": row.specification,
        "grade": row.grade,
        "brand": row.brand,
        "manufacturer": row.manufacturer,
        "structural_part": row.structural_part,
        "sample_quantity": row.sample_quantity,
        "batch_number": row.batch_number,
        "age": row.age,
        "receipt_id": row.receipt_id,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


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


if __name__ == "__main__":
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起；
    # run() 阻塞运行，直到客户端断开连接（ch6 同款入口形态）
    server.run(transport="stdio")
