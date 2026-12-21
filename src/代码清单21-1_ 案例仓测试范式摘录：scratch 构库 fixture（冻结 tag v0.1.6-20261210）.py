SCRATCH_DB = "lab_fastapi_scratch"

def _sql_exec(engine: Engine, statement: str) -> None:
    """DDL 专用（CREATE/DROP DATABASE 不能进事务块）：AUTOCOMMIT 直发。"""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(statement))

def _scratch_urls() -> tuple[object, object]:
    """fail-fast 在 fixture 内而非 import 期：pytest 收集（trace collect-only）不碰 env。"""
    raw = os.environ.get("DATABASE_URL")
    if raw is None or raw == "":
        raise RuntimeError(
            "env DATABASE_URL required —— L4 打 PG 真库（scratch 库与其同服务器）；"
            "gate 表驱动注入 lab_test URL（L4_DB_INJECT_REPOS，2026-09-30 人裁），"
            "手工跑先显式 export（suite 硬规则 §1）"
        )
    server = make_url(normalize_database_url(raw))
    # scratch 与测试库同服务器：借 DATABASE_URL 的 host/凭据，库名换成 scratch
    return server.set(database="postgres"), server.set(database=SCRATCH_DB)

@pytest.fixture(scope="session")
def scratch_engine() -> Iterator[Engine]:
    """每轮测试独占 scratch 库：DROP→CREATE→真实 schema create_all→收工 DROP。

    WITH (FORCE) 兜底上次异常退出残留的连接（PG 13+）。
    """
    admin_url, scratch_url = _scratch_urls()  # fail-fast：无 DATABASE_URL 即红
    admin = create_engine(admin_url)
    _sql_exec(admin, f'DROP DATABASE IF EXISTS "{SCRATCH_DB}" WITH (FORCE)')
    _sql_exec(admin, f'CREATE DATABASE "{SCRATCH_DB}"')
    engine = create_engine(scratch_url, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()
    _sql_exec(admin, f'DROP DATABASE "{SCRATCH_DB}" WITH (FORCE)')
    admin.dispose()