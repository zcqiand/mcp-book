# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import json
import os
from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from lab_management_system_fastapi.entities import Samples, TestRecords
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

    为什么照抄而不是重写：写入工具与读工具共享同一个连接面，方言与池行为
    分叉会让「同一份数据两种视图」；expire_on_commit=False 让提交后返回的
    记录体不依赖过期刷新，工具拿到的是已提交的值。
    """
    engine = create_engine(normalize_database_url(database_url), pool_pre_ping=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


SessionLocal = build_session_factory(DATABASE_URL)

# 家族 dev 默认租户（LAB_SAAS_DEFAULT_TENANT_ID 同源）。第 18 章工具层仍无
# 鉴权上下文（token 面在第 14 章），与第 17 章读工具同口径：显式参数占位，
# 真实部署应从凭证取租户
DEFAULT_TENANT = "TENANT-001"

# 判定值域（工具层收紧）：取实码 ReceiptResult 枚举的非空值（pass/fail）。
# 实码 verdict 列是自由文本（PATCH 请求体 StrictStr 无枚举），但家族码表
# 只认这两个判定值——工具在入口拦下脏值，不让"判定 Excellence"这类
# 模型幻觉词落库污染报表统计面
VALID_VERDICTS = ("pass", "fail")

def _now_iso() -> str:
    """家族 inspection_support.now_iso 的镜像（UTC ISO_OFFSET 形，+00:00 后缀）。

    不直接 import 的原因见文件头「复用仓内还是另起」：import 链拖 fastapi。
    镜像实现逐字对齐家族源（datetime.now(UTC).isoformat()），不另造格式。
    """
    return datetime.now(UTC).isoformat()


server = MCPServer(name="lab-test-record-write")