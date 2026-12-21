# 用途：ch018 章级验证库构库 + 主链种子——本机 embedded-postgres 上建 lab_ch18_verify，
#       按冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all 构表（ch15 conftest 同款配方），
#       Contracts -> SampleReceipts -> Samples 主链 + 检测记录写入域 FK 前置件
#       （InspectionParameters/InspectionStandards，test_records 外键靶子）+ 检测记录种子 2 行
#       （一行已判定 pass 供幂等/冲突实验，一行未判定供正常流转），并产出 ch18-db-schema.txt
# 输入：无命令行参数；连接参数在下方常量（127.0.0.1:54321 postgres/postgres，本机实例）
# Output：stdout 读数 + output/xr-know-027/_work/receipts/ch18-db-schema.txt；确定性（同输入同输出）
# 复用提示：仅本章一次性；重跑会 DROP 重建 lab_ch18_verify，不影响其他库（禁碰 lab_ch15/17_verify）；
#          禁改任何共享/生产 PG——本脚本只碰 127.0.0.1:54321
import sys

sys.stdout.reconfigure(encoding="utf-8")

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

# PYTHONPATH 指向冻结仓 src（只读 import，禁 checkout/改文件）
from lab_management_system_fastapi.entities import (
    Base,
    Contracts,
    InspectionParameters,
    InspectionReportNames,
    InspectionSpecialties,
    InspectionStandards,
    SampleReceipts,
    Samples,
    TestRecords,
)
# 家族方言归一（postgresql:// -> postgresql+psycopg2://）：裸 postgresql:// 会被
# SQLAlchemy 2.x 路由到 psycopg3（本环境未装 psycopg3），工具件与构库件同款复用
from lab_management_system_fastapi.impl.config import normalize_database_url

HOST, PORT, USER, PASSWORD = "127.0.0.1", 54321, "postgres", "postgres"
DB = "lab_ch18_verify"
ADMIN_URL = normalize_database_url(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/postgres")
DB_URL = normalize_database_url(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/{DB}")

RECEIPT = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch18-db-schema.txt"

T = "2026-09-30T08:00:00+00:00"  # 字典基准时刻（ch15 conftest 同款口径）


def sql_exec(engine, statement: str) -> None:
    """DDL 专用（CREATE/DROP DATABASE 不能进事务块）：AUTOCOMMIT 直发（conftest 同款）。"""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(statement))


def seed(session: Session) -> None:
    # ---- FK 前置件一：字典三件（合同专业 / 委托单类别的 RESTRICT 靶子，ch17 同款）----
    session.add(InspectionSpecialties(
        code="SP-01", official_no="OF-01", name="混凝土结构检测",
        is_official=True, enabled=True, sort_order=1,
        created_at=T, updated_at=T,
    ))
    session.add(InspectionReportNames(
        code="RN-01", name="混凝土抗压强度检测报告", full_name="检测报告（2026）抗字第0001号",
        template_path="templates/compression.docx", summary_name="抗压汇总",
        ext_fields=[], description=None, sort_order=1, created_at=T, updated_at=T,
    ))
    session.add(InspectionReportNames(
        code="RN-02", name="钢筋试件拉伸检测报告", full_name=None,
        template_path=None, summary_name=None,
        ext_fields=[], description=None, sort_order=2, created_at=T, updated_at=T,
    ))
    # ---- FK 前置件二：检测字典两件（test_records.parameter_code RESTRICT /
    #      standard_code SET NULL 的靶子——写入域种子，第 17 章不需要本章补）----
    session.add(InspectionParameters(
        code="PM-CONCRETE-COMPRESS", name="混凝土抗压强度", raw_name="混凝土抗压强度",
        canonical_name="混凝土抗压强度", aliases=[], source_type="official",
        sort_order=1, created_at=T, updated_at=T,
        method_text="GB/T 50081 标准试块抗压", unit="MPa",
    ))
    session.add(InspectionStandards(
        code="ST-GB50081", name="混凝土物理力学性能试验方法标准", status="active",
        sort_order=1, created_at=T, updated_at=T, version="2019",
    ))
    # ---- 合同三份（status 按 contracts.status 码表：active；ch17 同款）----
    contracts = [
        Contracts(
            id="HC-2026-0101", contract_code="HT-2026-0101", client_unit="城建三局",
            project_name="滨江花园二期", construction_unit="城建三局滨江项目部",
            witness_unit="中环监理", witness="王建国", status="active",
            created_at="2026-11-20T09:00:00+00:00", updated_at="2026-11-20T09:00:00+00:00",
            tenant_id="TENANT-001", inspection_specialty_code="SP-01",
            project_location="城东滨江西路 12 号", building_unit="城建三局", supervisor_unit="中环监理",
        ),
        Contracts(
            id="HC-2026-0102", contract_code="HT-2026-0102", client_unit="路桥集团",
            project_name="城东快速路改造", construction_unit="路桥集团二标段",
            witness_unit="恒信监理", witness="赵敏", status="active",
            created_at="2026-11-25T10:30:00+00:00", updated_at="2026-11-25T10:30:00+00:00",
            tenant_id="TENANT-001", inspection_specialty_code="SP-01",
            project_location="城东大道 K3+200", building_unit="路桥集团", supervisor_unit="恒信监理",
        ),
        Contracts(
            id="HC-2026-0103", contract_code="HT-2026-0103", client_unit="云顶置业",
            project_name="云顶雅苑一期", construction_unit="华建五公司",
            witness_unit="中环监理", witness="李文波", status="active",
            created_at="2026-12-01T14:00:00+00:00", updated_at="2026-12-01T14:00:00+00:00",
            tenant_id="TENANT-001", inspection_specialty_code="SP-01",
            project_location="南湖片区云顶路 8 号", building_unit="华建五公司", supervisor_unit="中环监理",
        ),
    ]
    for c in contracts:
        session.add(c)
    # ---- 委托单四张（flow_status 覆盖流转链四态；ch17 同款）----
    receipts = [
        SampleReceipts(
            id="HR-2026-0101", contract_id="HC-2026-0101", commission_code="WT-2026-0101",
            commission_date="2026-12-01", category_code="RN-01", received_by="李芳",
            sample_source="工地搅拌站取样", test_category="委托检测", flow_status="issuance",
            flow_history=[
                {"stage": "receiving", "at": "2026-12-01T09:10:00+00:00", "by": "李芳"},
                {"stage": "task_assignment", "at": "2026-12-01T10:00:00+00:00", "by": "陈工"},
                {"stage": "data_entry", "at": "2026-12-03T15:30:00+00:00", "by": "检测员周洁"},
                {"stage": "review", "at": "2026-12-05T09:00:00+00:00", "by": "审核人吴强"},
                {"stage": "approval", "at": "2026-12-06T11:20:00+00:00", "by": "批准人郑华"},
                {"stage": "issuance", "at": "2026-12-08T16:00:00+00:00", "by": "发证人李芳"},
            ],
            created_at="2026-12-01T09:10:00+00:00", updated_at="2026-12-08T16:00:00+00:00",
            tenant_id="TENANT-001", project_name="滨江花园二期", client_unit="城建三局",
        ),
        SampleReceipts(
            id="HR-2026-0102", contract_id="HC-2026-0101", commission_code="WT-2026-0102",
            commission_date="2026-12-05", category_code="RN-01", received_by="李芳",
            sample_source="工地现场成型试块", test_category="委托检测", flow_status="data_entry",
            flow_history=[
                {"stage": "receiving", "at": "2026-12-05T08:40:00+00:00", "by": "李芳"},
                {"stage": "task_assignment", "at": "2026-12-05T09:30:00+00:00", "by": "陈工"},
                {"stage": "data_entry", "at": "2026-12-09T14:00:00+00:00", "by": "检测员周洁"},
            ],
            created_at="2026-12-05T08:40:00+00:00", updated_at="2026-12-09T14:00:00+00:00",
            tenant_id="TENANT-001", project_name="滨江花园二期", client_unit="城建三局",
        ),
        SampleReceipts(
            id="HR-2026-0103", contract_id="HC-2026-0102", commission_code="WT-2026-0103",
            commission_date="2026-12-08", category_code="RN-02", received_by="马涛",
            sample_source="钢厂到货取样", test_category="委托检测", flow_status="review",
            flow_history=[
                {"stage": "receiving", "at": "2026-12-08T10:20:00+00:00", "by": "马涛"},
                {"stage": "task_assignment", "at": "2026-12-08T11:00:00+00:00", "by": "陈工"},
                {"stage": "data_entry", "at": "2026-12-10T16:45:00+00:00", "by": "检测员孙宇"},
                {"stage": "review", "at": "2026-12-12T09:15:00+00:00", "by": "审核人吴强"},
            ],
            created_at="2026-12-08T10:20:00+00:00", updated_at="2026-12-12T09:15:00+00:00",
            tenant_id="TENANT-001", project_name="城东快速路改造", client_unit="路桥集团",
        ),
        SampleReceipts(
            id="HR-2026-0104", contract_id="HC-2026-0103", commission_code="WT-2026-0104",
            commission_date="2026-12-10", category_code="RN-01", received_by="李芳",
            sample_source="工地搅拌站取样", test_category="委托检测", flow_status="receiving",
            flow_history=[
                {"stage": "receiving", "at": "2026-12-10T09:05:00+00:00", "by": "李芳"},
            ],
            created_at="2026-12-10T09:05:00+00:00", updated_at="2026-12-10T09:05:00+00:00",
            tenant_id="TENANT-001", project_name="云顶雅苑一期", client_unit="云顶置业",
        ),
    ]
    for r in receipts:
        session.add(r)
    # ---- 样品八件（ch17 同款；S-2026-0104-01 留作登记工具的写入靶位）----
    samples = [
        Samples(
            id="S-2026-0101-01", receipt_id="HR-2026-0101", sample_code="YP-2026-0101-01",
            sample_name="混凝土试块", specification="150x150x150 标准试块", grade="C30",
            brand=None, manufacturer="城建三局搅拌站", structural_part="3 层剪力墙",
            represent_quantity="600 m3", sample_quantity="1 组 / 3 块", batch_number="PC-20261201-A",
            supply_unit="城建三局搅拌站", arrival_date="2026-12-01", sampling_date="2026-11-28",
            curing_condition="标准养护", age="28d", ext={}, remark=None,
            created_at="2026-12-01T09:20:00+00:00", updated_at="2026-12-01T09:20:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0101-02", receipt_id="HR-2026-0101", sample_code="YP-2026-0101-02",
            sample_name="混凝土试块", specification="150x150x150 标准试块", grade="C30",
            brand=None, manufacturer="城建三局搅拌站", structural_part="3 层剪力墙",
            represent_quantity="600 m3", sample_quantity="1 组 / 3 块", batch_number="PC-20261201-A",
            supply_unit="城建三局搅拌站", arrival_date="2026-12-01", sampling_date="2026-11-28",
            curing_condition="标准养护", age="28d", ext={}, remark=None,
            created_at="2026-12-01T09:21:00+00:00", updated_at="2026-12-01T09:21:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0101-03", receipt_id="HR-2026-0101", sample_code="YP-2026-0101-03",
            sample_name="混凝土试块", specification="150x150x150 标准试块", grade="C35",
            brand=None, manufacturer="城建三局搅拌站", structural_part="地下室外墙",
            represent_quantity="450 m3", sample_quantity="1 组 / 3 块", batch_number="PC-20261201-B",
            supply_unit="城建三局搅拌站", arrival_date="2026-12-01", sampling_date="2026-11-29",
            curing_condition="标准养护", age="28d", ext={}, remark=None,
            created_at="2026-12-01T09:22:00+00:00", updated_at="2026-12-01T09:22:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0102-01", receipt_id="HR-2026-0102", sample_code="YP-2026-0102-01",
            sample_name="混凝土试块", specification="100x100x100 非标试块", grade="C30",
            brand=None, manufacturer="城建三局项目部试验室", structural_part="5 层楼板",
            represent_quantity="300 m3", sample_quantity="1 组 / 3 块", batch_number="PC-20261205-A",
            supply_unit="城建三局项目部", arrival_date="2026-12-05", sampling_date="2026-12-02",
            curing_condition="同条件养护", age="7d", ext={}, remark="早龄期强度参考值",
            created_at="2026-12-05T08:50:00+00:00", updated_at="2026-12-05T08:50:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0102-02", receipt_id="HR-2026-0102", sample_code="YP-2026-0102-02",
            sample_name="混凝土试块", specification="150x150x150 标准试块", grade="C30",
            brand=None, manufacturer="城建三局项目部试验室", structural_part="5 层柱",
            represent_quantity="300 m3", sample_quantity="1 组 / 3 块", batch_number="PC-20261205-B",
            supply_unit="城建三局项目部", arrival_date="2026-12-05", sampling_date="2026-12-02",
            curing_condition="标准养护", age="28d", ext={}, remark=None,
            created_at="2026-12-05T08:52:00+00:00", updated_at="2026-12-05T08:52:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0103-01", receipt_id="HR-2026-0103", sample_code="YP-2026-0103-01",
            sample_name="钢筋试件", specification="HRB400E 直径 25mm", grade="HRB400E",
            brand="沙钢", manufacturer="江苏沙钢集团", structural_part="桥梁墩柱",
            represent_quantity="60 t", sample_quantity="2 件 / 组", batch_number="GJ-20261208-01",
            supply_unit="路桥集团材料部", arrival_date="2026-12-08", sampling_date="2026-12-08",
            curing_condition="常温", age=None, ext={}, remark=None,
            created_at="2026-12-08T10:30:00+00:00", updated_at="2026-12-08T10:30:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0103-02", receipt_id="HR-2026-0103", sample_code="YP-2026-0103-02",
            sample_name="钢筋试件", specification="HRB400E 直径 16mm", grade="HRB400E",
            brand="沙钢", manufacturer="江苏沙钢集团", structural_part="桥梁箱梁",
            represent_quantity="45 t", sample_quantity="2 件 / 组", batch_number="GJ-20261208-02",
            supply_unit="路桥集团材料部", arrival_date="2026-12-08", sampling_date="2026-12-08",
            curing_condition="常温", age=None, ext={}, remark=None,
            created_at="2026-12-08T10:32:00+00:00", updated_at="2026-12-08T10:32:00+00:00",
            tenant_id="TENANT-001",
        ),
        Samples(
            id="S-2026-0104-01", receipt_id="HR-2026-0104", sample_code="YP-2026-0104-01",
            sample_name="混凝土试块", specification="150x150x150 标准试块", grade="C25",
            brand=None, manufacturer="云顶雅苑搅拌站", structural_part="2 层剪力墙",
            represent_quantity="500 m3", sample_quantity="1 组 / 3 块", batch_number="PC-20261210-A",
            supply_unit="云顶雅苑搅拌站", arrival_date="2026-12-10", sampling_date="2026-12-07",
            curing_condition="标准养护", age="28d", ext={}, remark=None,
            created_at="2026-12-10T09:15:00+00:00", updated_at="2026-12-10T09:15:00+00:00",
            tenant_id="TENANT-001",
        ),
    ]
    for s in samples:
        session.add(s)
    # ---- 检测记录两行（写入域种子：一行已判定供幂等/冲突实验，一行未判定供正常流转；
    #      其余样品的检测记录留白位——登记工具的写入空间，不在种子层预占）----
    session.add(TestRecords(
        id="TR-SEED-0001", tenant_id="TENANT-001", sample_id="S-2026-0101-01",
        parameter_code="PM-CONCRETE-COMPRESS", standard_code="ST-GB50081",
        requirement_code=None, requirement="28d 抗压强度 ≥ 30.0 MPa（C30）",
        result="34.2 MPa", verdict="pass",
        created_at="2026-12-11T10:00:00+00:00", updated_at="2026-12-11T15:30:00+00:00",
    ))
    session.add(TestRecords(
        id="TR-SEED-0002", tenant_id="TENANT-001", sample_id="S-2026-0102-01",
        parameter_code="PM-CONCRETE-COMPRESS", standard_code=None,
        requirement_code=None, requirement="7d 抗压强度 ≥ 20.0 MPa（C30 同条件）",
        result="24.6 MPa", verdict=None,
        created_at="2026-12-11T11:00:00+00:00", updated_at="2026-12-11T11:00:00+00:00",
    ))


def main() -> int:
    admin = create_engine(ADMIN_URL)
    sql_exec(admin, f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')
    sql_exec(admin, f'CREATE DATABASE "{DB}"')
    admin.dispose()

    engine = create_engine(DB_URL, pool_pre_ping=True)
    # 冻结 tag 实码 Base.metadata.create_all：表结构与 case 仓 v0.1.6-20261210 逐字一致
    # （ch15 conftest scratch_engine 同款配方；25 张表全建，种子只填主链+写入域前置件）
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed(session)
        session.commit()

    lines = [
        "===== ch018 章级验证库 schema 收口 =====",
        f"date: 2026-12-17",
        f"database: {DB} @ {HOST}:{PORT} (embedded-postgres, postgres/postgres)",
        "schema source: 冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all（conftest.py 同款配方）",
    ]
    total = 0
    with engine.connect() as conn:
        for table in sorted(Base.metadata.tables):
            n = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar_one()
            total += n
            lines.append(f"  {table}: {n} rows")
        lines.append(f"row total: {total}")
    engine.dispose()
    report = "\n".join(lines)
    print(report)
    with open(RECEIPT, "w", encoding="utf-8") as f:
        f.write(report + "\n")
    print("schema receipt ->", RECEIPT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
