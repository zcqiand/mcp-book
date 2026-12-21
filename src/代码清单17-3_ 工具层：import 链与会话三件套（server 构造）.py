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