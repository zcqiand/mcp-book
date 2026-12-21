# 用途：ch020 章级验证库构库 + 演练种子——本机 embedded-postgres 上建 lab_ch20_verify，
#       按冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all 构表（ch15/19 同款配方），
#       种子面向演练判读力设计（瘦版 ch19 配方）：SP-01 专业 + RN-01 报告名称（receipts FK 链）
#       + 合同 1 + 委托单 2 + 样品 2（含一发关键字可命中的钢筋试件），
#       并产出 ch20-db-schema.txt（逐表行数，两处落盘）
# 输入：无命令行参数；连接参数在下方常量（127.0.0.1:54321 postgres/postgres，本机实例）
# Output：stdout 读数 + lab/ch20/_work/ch20-db-schema.txt + 项目 _work/receipts/ch20-db-schema.txt
#         + lab/ch20/_work/ch20-seed-state.json（期望读数，供演练断言）；确定性（同输入同输出）
# 复用提示：仅本章一次性；重跑会 DROP 重建 lab_ch20_verify（禁碰 lab_ch15/17/18/19_verify）；
#          禁改任何共享/生产 PG——本脚本只碰 127.0.0.1:54321
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

# 自含运行：冻结仓 src（只读 import，禁 checkout/改文件）直接进 sys.path
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"
sys.path.insert(0, FROZEN_SRC)

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from lab_management_system_fastapi.entities import (
    Base,
    Contracts,
    InspectionReportNames,
    InspectionSpecialties,
    SampleReceipts,
    Samples,
)
# 家族方言归一：裸 postgresql:// 会被 SQLAlchemy 2.x 路由到 psycopg3（本环境未装）
from lab_management_system_fastapi.impl.config import normalize_database_url

HOST, PORT, USER, PASSWORD = "127.0.0.1", 54321, "postgres", "postgres"
DB = "lab_ch20_verify"
ADMIN_URL = normalize_database_url(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/postgres")
DB_URL = normalize_database_url(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/{DB}")

WORK_DIR = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\code\mcp-book\lab\ch20\_work"
RECEIPTS_DIR = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts"

T = "2026-09-30T08:00:00+00:00"  # 字典基准时刻（ch15/17/18/19 conftest 同款口径）
TENANT = "TENANT-001"


def sql_exec(engine, statement: str) -> None:
    """DDL 专用（CREATE/DROP DATABASE 不能进事务块）：AUTOCOMMIT 直发（conftest 同款）。"""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(statement))


def seed(session: Session) -> None:
    # ---- FK 链：专业（contracts FK）→ 报告名称（receipts.category_code FK）----
    session.add(InspectionSpecialties(
        code="SP-01", official_no="OF-01", name="混凝土结构检测",
        is_official=True, enabled=True, sort_order=1, created_at=T, updated_at=T,
    ))
    session.add(InspectionReportNames(
        code="RN-01", name="混凝土抗压强度检测报告", full_name=None, template_path=None,
        summary_name="混凝土抗压强度汇总", ext_fields=[], description=None,
        sort_order=1, created_at=T, updated_at=T,
    ))
    # ---- 合同 1（委托单 FK 前置件）----
    session.add(Contracts(
        id="HC-2026-0301", contract_code="HT-2026-0301", client_unit="城建三局",
        project_name="滨江花园二期", construction_unit="城建三局项目部",
        witness_unit="中环监理", witness="王建国", status="active",
        created_at=T, updated_at=T, tenant_id=TENANT,
        inspection_specialty_code="SP-01", project_location="城东",
        building_unit="城建三局", supervisor_unit="中环监理",
    ))
    # ---- 委托单 2 + 样品 2：判读底数（演练断言的唯一事实源）----
    #   全量列表 rows=2；keyword=钢筋 → 1 行；keyword=混凝土 → 1 行；
    #   get_sample S-2026-0301-01 命中；S-9999-9999 → SAMPLE_NOT_FOUND
    for rid, wcode, cdate, flow, result in (
        ("HR-2026-0301", "WT-2026-0301", "2026-12-01", "data_entry", None),
        ("HR-2026-0302", "WT-2026-0302", "2026-12-05", "issuance", "pass"),
    ):
        session.add(SampleReceipts(
            id=rid, contract_id="HC-2026-0301", commission_code=wcode, commission_date=cdate,
            category_code="RN-01", received_by="李芳", sample_source="工地搅拌站取样",
            test_category="委托检测", flow_status=flow,
            flow_history=[{"stage": flow, "at": T, "by": "种子数据"}],
            result=result, report_code="BG-2026-0302" if result else None,
            created_at=T, updated_at=T, tenant_id=TENANT,
            project_name="滨江花园二期", client_unit="城建三局",
        ))
    for sid, rid, code, name, grade in (
        ("S-2026-0301-01", "HR-2026-0301", "YP-2026-0301-01", "混凝土试块", "C30"),
        ("S-2026-0302-01", "HR-2026-0302", "YP-2026-0302-01", "钢筋试件", "HRB400E"),
    ):
        session.add(Samples(
            id=sid, receipt_id=rid, sample_code=code, sample_name=name,
            specification="150x150x150 标准试块", grade=grade, brand=None,
            manufacturer="城建三局搅拌站", structural_part="3 层剪力墙",
            represent_quantity="600 m3", sample_quantity="1 组 / 3 块",
            batch_number="PC-SEED", supply_unit="城建三局搅拌站",
            arrival_date="2026-12-01", sampling_date="2026-12-01",
            curing_condition="标准养护", age="28d", ext={}, remark=None,
            created_at=T, updated_at=T, tenant_id=TENANT,
        ))


def main() -> int:
    admin = create_engine(ADMIN_URL)
    sql_exec(admin, f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')
    sql_exec(admin, f'CREATE DATABASE "{DB}"')
    admin.dispose()

    engine = create_engine(DB_URL, pool_pre_ping=True)
    # 冻结 tag 实码 Base.metadata.create_all：表结构与 case 仓 v0.1.6-20261210 逐字一致
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed(session)
        session.commit()

    lines = [
        "===== ch020 章级验证库 schema 收口 =====",
        "date: 2026-12-17",
        f"database: {DB} @ {HOST}:{PORT} (embedded-postgres, postgres/postgres)",
        "schema source: 冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all（ch15/19 同款配方）",
        "seed design: 演练判读力种子（合同1+委托单2+样品2；keyword=钢筋/混凝土 各命中1行）",
    ]
    total = 0
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for table in sorted(Base.metadata.tables):
            n = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar_one()
            counts[table] = n
            total += n
            if n:
                lines.append(f"  {table}: {n} rows")
        lines.append(f"row total (non-empty tables listed): {total}")
    engine.dispose()
    report = "\n".join(lines)
    print(report)
    for path in (WORK_DIR + r"\ch20-db-schema.txt", RECEIPTS_DIR + r"\ch20-db-schema.txt"):
        with open(path, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    print("schema receipt ->", WORK_DIR + r"\ch20-db-schema.txt")
    print("schema receipt ->", RECEIPTS_DIR + r"\ch20-db-schema.txt")

    # 期望读数快照（演练脚本断言的唯一事实源；同 ch19 的 seed-state 纪律）
    state = {
        "expected_list_all_rows": 2,
        "expected_keyword_rebar_rows": 1,
        "expected_keyword_concrete_rows": 1,
        "expected_detail_sample": "S-2026-0301-01",
        "expected_detail_code": "YP-2026-0301-01",
    }
    state_path = WORK_DIR + r"\ch20-seed-state.json"
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("seed state ->", state_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
