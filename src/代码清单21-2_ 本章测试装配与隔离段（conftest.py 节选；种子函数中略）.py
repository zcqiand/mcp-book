HERE = Path(__file__).resolve().parent
LAB = HERE.parent
# 冻结 tag v0.1.6-20261210 src 快照（只读 import；ch15 verify 抽取件，与写作用码同源）
FROZEN_SRC = Path(r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src")

for _p in (FROZEN_SRC, LAB / "ch17", LAB / "ch18", LAB / "ch20"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

HOST, PORT, USER, PASSWORD = "127.0.0.1", 54321, "postgres", "postgres"
DB_NAME = "lab_ch21_verify"
ADMIN_URL = f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/postgres"
SERVER_URL = f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/{DB_NAME}"

# 工具模块（ch17/18）在 import 期读 env 构造 SessionFactory：env 必须先于
# 测试模块导入就位——conftest 先于 test 模块加载，这里设 env 即满足
os.environ["DATABASE_URL"] = SERVER_URL

# （中略：_sql_exec 与种子函数 _seed；_sql_exec 与清单 21-1 同款，_seed 逐行镜像 ch18/_work/seed_db.py）

@pytest.fixture(scope="session")
def verify_db() -> Iterator[Engine]:
    # （docstring 中略）
    from lab_management_system_fastapi.entities import Base
    from lab_management_system_fastapi.impl.config import normalize_database_url

    admin = create_engine(normalize_database_url(ADMIN_URL))
    _sql_exec(admin, f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')
    _sql_exec(admin, f'CREATE DATABASE "{DB_NAME}"')
    admin.dispose()

    engine = create_engine(normalize_database_url(SERVER_URL), pool_pre_ping=True)
    Base.metadata.create_all(engine)
    _seed(engine)
    yield engine
    engine.dispose()

@pytest.fixture()
def clean_write_state(verify_db: Engine) -> Iterator[Engine]:
    """写入域测试的函数级行清理（隔离策略见文件头第 3 点）。

    teardown 两步：删本套测试写入的所有 TR-CH21-% 行 + 把种子行
    TR-SEED-0002 的判定复位为 NULL（verdict 流转测试会改动它）。
    查询测试不挂本 fixture——只读面没有清理需求，少一次 DB 往返。
    """
    yield verify_db
    with verify_db.begin() as conn:
        conn.execute(text("DELETE FROM test_records WHERE id LIKE 'TR-CH21-%'"))
        conn.execute(text(
            "UPDATE test_records SET verdict = NULL, updated_at = '2026-12-11T11:00:00+00:00' "
            "WHERE id = 'TR-SEED-0002'"
        ))

def payload_of(exc: Exception) -> dict:
    """从 call_tool 抛出的 ToolError 文本中还原结构化错误负载。

    2.3.0 实测（ch21 探针）：工具体抛的 ToolError 经 server.call_tool
    原样穿透（不折成 isError 结果），异常文本 = 'Error executing tool
    <name>: <payload JSON>'。按第一个 '{' 截取 JSON 再解析，不按 ': '
    切分——payload 内部自带冒号空格，切分会截断。
    """
    raw = str(exc)
    return json.loads(raw[raw.index("{"):])