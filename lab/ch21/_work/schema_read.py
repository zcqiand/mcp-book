# 用途：ch021 章级验证库 schema 收口——逐表行数对照，产出 ch21-db-schema.txt
# 输入：无命令行参数；连接参数在下方常量（lab_ch21_verify 由 conftest.py 构库种子）
# Output：stdout 读数 + output/xr-know-027/_work/receipts/ch21-db-schema.txt；确定性（同输入同输出）
# 复用提示：仅本章一次性；库由 pytest 会话 fixture 构造（重跑 pytest 会 DROP 重建）；
#          禁碰 lab_ch15/17/18/19/20_verify 与共享/生产 PG
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # conftest 同款路径注入

from conftest import SERVER_URL, verify_db  # noqa: E402  （复用装配常量；verify_db 仅取 fixture 元数据）
from sqlalchemy import create_engine, text  # noqa: E402
from lab_management_system_fastapi.entities import Base  # noqa: E402
from lab_management_system_fastapi.impl.config import normalize_database_url  # noqa: E402

RECEIPT = Path(r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch21-db-schema.txt")

engine = create_engine(normalize_database_url(SERVER_URL), pool_pre_ping=True)
lines = [
    "===== ch021 章级验证库 schema 收口 =====",
    "date: 2026-12-17",
    "database: lab_ch21_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)",
    "schema source: 冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all（ch21/conftest.py session fixture 同款配方）",
    "seed: 逐行镜像 ch18/_work/seed_db.py（合同 3 / 委托单 4 / 样品 8 / 字典 5 / 检测记录 2）；"
    "test_records 中 TR-CH21-% 行已由 clean_write_state teardown 清场",
]
total = 0
with engine.connect() as conn:
    for table in sorted(Base.metadata.tables):
        n = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar_one()
        total += n
        lines.append(f"  {table}: {n} rows")
    lines.append(f"row total: {total}")
engine.dispose()
report = "\n".join(lines) + "\n"
print(report)
RECEIPT.write_text(report, encoding="utf-8")
print("schema receipt ->", RECEIPT)
