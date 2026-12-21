# env fail-fast（家族硬规则，impl/config.py 同款口径）：连不上库的 server
# 宁可启动即红，也不带默认连接串静默挂到错误环境上
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("env DATABASE_URL required（禁默认值兜底）")


def build_session_factory(database_url: str) -> sessionmaker:
    """家族会话三件套（app.py create_app 逐行同构）：方言归一 + 预检 + 不过期。

    读面与第 17/18 章工具共享同一个连接面：方言与池行为分叉会让「同一份
    数据两种视图」；资源层只读不开事务（单条 SELECT 自身原子），不套
    session.begin()。
    """
    engine = create_engine(normalize_database_url(database_url), pool_pre_ping=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


SessionLocal = build_session_factory(DATABASE_URL)

# 家族 dev 默认租户（LAB_SAAS_DEFAULT_TENANT_ID 同源）。资源面无参数口
# （第 13 章词面：resource 按 URI 寻址、不接受参数），本章亦无鉴权上下文
# （token 面在第 14 章）：租户只能取模块常量占位，真实部署应从凭证取租户
DEFAULT_TENANT = "TENANT-001"

# （中略：import 链、镜像常量与口径镜像函数四件见清单 19-3；统计聚合主体见清单 19-4）

server = MCPServer(name="lab-stats")


@server.resource("stats://dashboard", name="dashboard-stats", mime_type="application/json")
def dashboard_stats() -> str:
    """仪表盘统计全量（GET /api/summary/stats 口径，读取时现查真实库）。"""
    # 显式序列化成 JSON 文本：SDK 会把返回值装进 contents[0].text，
    # mime_type=application/json 的承诺与内容形态保持一致（第 13 章同款）
    return json.dumps(_dashboard_payload(DEFAULT_TENANT), ensure_ascii=False)


@server.resource("stats://categories", name="summary-categories", mime_type="application/json")
def summary_categories() -> str:
    """在册报告类别索引（模板地址的取值参考，读取时现查真实库）。"""
    return json.dumps(_categories_payload(DEFAULT_TENANT), ensure_ascii=False)


@server.resource("stats://summary/{category_code}", mime_type="application/json")
def summary_by_category(category_code: str) -> str:
    """按报告类别读取汇总行集（GET /api/summary 口径，ALL=不过滤）。"""
    return json.dumps(_summary_payload(DEFAULT_TENANT, category_code), ensure_ascii=False)


if __name__ == "__main__":
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起；
    # run() 阻塞运行，直到客户端断开连接（ch6/ch18 同款入口形态）
    server.run(transport="stdio")