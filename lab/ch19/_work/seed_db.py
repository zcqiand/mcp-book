# 用途：ch019 章级验证库构库 + 统计面种子——本机 embedded-postgres 上建 lab_ch19_verify，
#       按冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all 构表（ch15 conftest 同款配方），
#       种子面向统计判读力设计：receipts 8 行覆盖 flow_status 七态 + 类别四档
#       （RN-01/RN-02/RN-03 关键词可命中 concrete/rebar/sand，RN-04 summary_name=None
#       供「未知材料落榜」判读）+ result pass/fail/None 三态 + report_code 有无对照 +
#       「今日」双钟两行（R7 created_at=种子时刻 UTC、R8 test_start_date=本机今日），
#       samples 8 行、contracts 3 行、test_records 4 行（已判 pass/fail、未判两行；result 列 NOT NULL），
#       并产出 ch19-db-schema.txt（两处落盘）与 ch19-seed-state.json（期望统计，供 run 脚本断言）
# 输入：无命令行参数；连接参数在下方常量（127.0.0.1:54321 postgres/postgres，本机实例）
# Output：stdout 读数 + lab/ch19/_work/ch19-db-schema.txt + 项目 _work/receipts/ch19-db-schema.txt
#         + lab/ch19/_work/ch19-seed-state.json；确定性（除「今日」两行动态取种子时刻外同输入同输出）
# 复用提示：仅本章一次性；重跑会 DROP 重建 lab_ch19_verify，不影响其他库（禁碰 lab_ch15/17/18_verify）；
#          禁改任何共享/生产 PG——本脚本只碰 127.0.0.1:54321
import json
import sys
from datetime import UTC, date, datetime

sys.stdout.reconfigure(encoding="utf-8")

# 自含运行：冻结仓 src（只读 import，禁 checkout/改文件）直接进 sys.path，
# 不依赖调用方先设 PYTHONPATH（本件常被 venv python 裸拉起）
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"
sys.path.insert(0, FROZEN_SRC)

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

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
# SQLAlchemy 2.x 路由到 psycopg3（本环境未装 psycopg3），构库件与 server 件同款复用
from lab_management_system_fastapi.impl.config import normalize_database_url

HOST, PORT, USER, PASSWORD = "127.0.0.1", 54321, "postgres", "postgres"
DB = "lab_ch19_verify"
ADMIN_URL = normalize_database_url(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/postgres")
DB_URL = normalize_database_url(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/{DB}")

WORK_DIR = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\code\mcp-book\lab\ch19\_work"
RECEIPTS_DIR = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts"

T = "2026-09-30T08:00:00+00:00"  # 字典基准时刻（ch15/17/18 conftest 同款口径）
TENANT = "TENANT-001"


def sql_exec(engine, statement: str) -> None:
    """DDL 专用（CREATE/DROP DATABASE 不能进事务块）：AUTOCOMMIT 直发（conftest 同款）。"""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(statement))


def receipt_row(rid, cid, wcode, cdate, cat, flow, result, report_code, created_at,
                test_start_date=None, project="滨江花园二期", client="城建三局") -> SampleReceipts:
    """委托单行工厂：seed() 里的差异只剩业务字段，行构造不再逐行抄模板。

    统计面种子的判读力来自字段组合（状态/类别/结果/报告编号四维），工厂
    让每个维度的取值在调用处一眼可读，漏填维度比抄漏字段更容易发现。
    """
    history = [{"stage": flow, "at": created_at, "by": "种子数据"}]
    return SampleReceipts(
        id=rid, contract_id=cid, commission_code=wcode, commission_date=cdate,
        category_code=cat, received_by="李芳", sample_source="工地搅拌站取样",
        test_category="委托检测", flow_status=flow, flow_history=history,
        result=result, report_code=report_code, test_start_date=test_start_date,
        created_at=created_at, updated_at=created_at,
        tenant_id=TENANT, project_name=project, client_unit=client,
    )


def sample_row(sid, rid, code, name, grade, created_at) -> Samples:
    """样品行工厂：统计面只关心行数（sample_count=tenant 全计数），字段取 ch18 同款值域。"""
    return Samples(
        id=sid, receipt_id=rid, sample_code=code, sample_name=name,
        specification="150x150x150 标准试块", grade=grade, brand=None,
        manufacturer="城建三局搅拌站", structural_part="3 层剪力墙",
        represent_quantity="600 m3", sample_quantity="1 组 / 3 块",
        batch_number="PC-SEED", supply_unit="城建三局搅拌站",
        arrival_date=created_at[:10], sampling_date=created_at[:10],
        curing_condition="标准养护", age="28d", ext={}, remark=None,
        created_at=created_at, updated_at=created_at, tenant_id=TENANT,
    )


def seed(session: Session) -> None:
    # ---- FK 前置件：专业（contracts FK）/ 报告名称四档（receipts FK + 材料关键词靶）----
    session.add(InspectionSpecialties(
        code="SP-01", official_no="OF-01", name="混凝土结构检测",
        is_official=True, enabled=True, sort_order=1, created_at=T, updated_at=T,
    ))
    # summary_name 关键词档位（镜像 summary_impl._MATERIAL_KEYWORDS 的三类命中面）：
    # RN-01 含「混凝土」→ concrete；RN-02 含「钢筋」→ rebar；
    # RN-03 含「碎（卵）石」「颗粒级配」→ sand；RN-04 summary_name=None → 材料落榜
    for code, name, summary_name in (
        ("RN-01", "混凝土抗压强度检测报告", "混凝土抗压强度汇总"),
        ("RN-02", "钢筋试件拉伸检测报告", "钢筋试件拉伸汇总"),
        ("RN-03", "碎（卵）石颗粒级配检测报告", "碎（卵）石颗粒级配汇总"),
        ("RN-04", "未知材料类别检测报告", None),
    ):
        session.add(InspectionReportNames(
            code=code, name=name, full_name=None, template_path=None,
            summary_name=summary_name, ext_fields=[], description=None,
            sort_order=1, created_at=T, updated_at=T,
        ))
    # ---- 检测字典两件（test_records 外键靶；统计域不读这两表，写入域实验用）----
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
    # ---- 合同三份（contract_count=3 的判读底数）----
    contracts = [
        ("HC-2026-0201", "HT-2026-0201", "城建三局", "滨江花园二期"),
        ("HC-2026-0202", "HT-2026-0202", "路桥集团", "城东快速路改造"),
        ("HC-2026-0203", "HT-2026-0203", "云顶置业", "云顶雅苑一期"),
    ]
    for cid, ccode, client, project in contracts:
        session.add(Contracts(
            id=cid, contract_code=ccode, client_unit=client, project_name=project,
            construction_unit=f"{client}项目部", witness_unit="中环监理", witness="王建国",
            status="active", created_at=T, updated_at=T, tenant_id=TENANT,
            inspection_specialty_code="SP-01", project_location="城东",
            building_unit=client, supervisor_unit="中环监理",
        ))
    # ---- 「今日」双钟基准：种子时刻 UTC 与本机今日（统计窗的动态底料）----
    now_utc_iso = datetime.now(UTC).isoformat()
    today_local = date.today().isoformat()
    # ---- 委托单八行：状态七态 × 类别四档 × 结果三态 × 报告编号有无（判读力矩阵）----
    # 判读底数（冻结口径逐项可手算）：
    #   分桶: receiving=1(R7) task_assignment=1(R6) data_entry=2(R2,R3)
    #         review=1(R4) approval=1(R5) issuance=1(R1) archived=1(R8)
    #   材料桶: concrete=3(R1,R2,R7) rebar=3(R3,R4,R8) sand=1(R5) RN-04 落榜
    #   result=pass: R1,R3,R5,R8（4 行）；report_code 非空: R1,R3,R8（3 行）
    session.add(receipt_row("HR-2026-0201", "HC-2026-0201", "WT-2026-0201", "2026-12-01",
                            "RN-01", "issuance", "pass", "BG-2026-0201",
                            "2026-12-01T09:10:00+00:00", test_start_date="2026-12-02"))
    session.add(receipt_row("HR-2026-0202", "HC-2026-0201", "WT-2026-0202", "2026-12-05",
                            "RN-01", "data_entry", None, None,
                            "2026-12-05T08:40:00+00:00", test_start_date="2026-12-06"))
    session.add(receipt_row("HR-2026-0203", "HC-2026-0202", "WT-2026-0203", "2026-12-08",
                            "RN-02", "data_entry", "pass", "BG-2026-0203",
                            "2026-12-08T10:20:00+00:00", project="城东快速路改造", client="路桥集团"))
    session.add(receipt_row("HR-2026-0204", "HC-2026-0202", "WT-2026-0204", "2026-12-09",
                            "RN-02", "review", "fail", None,
                            "2026-12-09T09:00:00+00:00", project="城东快速路改造", client="路桥集团"))
    session.add(receipt_row("HR-2026-0205", "HC-2026-0203", "WT-2026-0205", "2026-12-10",
                            "RN-03", "approval", "pass", None,
                            "2026-12-10T11:00:00+00:00", project="云顶雅苑一期", client="云顶置业"))
    session.add(receipt_row("HR-2026-0206", "HC-2026-0203", "WT-2026-0206", "2026-12-11",
                            "RN-04", "task_assignment", None, None,
                            "2026-12-11T10:30:00+00:00", project="云顶雅苑一期", client="云顶置业"))
    # R7「今日」行：created_at=种子时刻（UTC 桶），test_start_date 留空
    session.add(receipt_row("HR-2026-0207", "HC-2026-0201", "WT-2026-0207", "2026-12-13",
                            "RN-01", "receiving", None, None, now_utc_iso))
    # R8「今日」行：test_start_date=本机今日（业务日历桶），created_at 是历史日期
    session.add(receipt_row("HR-2026-0208", "HC-2026-0202", "WT-2026-0208", "2026-12-12",
                            "RN-02", "archived", "pass", "BG-2026-0208",
                            "2026-12-12T15:00:00+00:00", test_start_date=today_local,
                            project="城东快速路改造", client="路桥集团"))
    # ---- 样品八件（每单一件；sample_count=8 判读底数）----
    samples = [
        ("S-2026-0201-01", "HR-2026-0201", "YP-2026-0201-01", "混凝土试块", "C30", "2026-12-01T09:20:00+00:00"),
        ("S-2026-0202-01", "HR-2026-0202", "YP-2026-0202-01", "混凝土试块", "C30", "2026-12-05T08:50:00+00:00"),
        ("S-2026-0203-01", "HR-2026-0203", "YP-2026-0203-01", "钢筋试件", "HRB400E", "2026-12-08T10:30:00+00:00"),
        ("S-2026-0204-01", "HR-2026-0204", "YP-2026-0204-01", "钢筋试件", "HRB400E", "2026-12-09T09:10:00+00:00"),
        ("S-2026-0205-01", "HR-2026-0205", "YP-2026-0205-01", "碎（卵）石", "II 类", "2026-12-10T11:10:00+00:00"),
        ("S-2026-0206-01", "HR-2026-0206", "YP-2026-0206-01", "待判材料试件", None, "2026-12-11T10:40:00+00:00"),
        ("S-2026-0207-01", "HR-2026-0207", "YP-2026-0207-01", "混凝土试块", "C25", now_utc_iso),
        ("S-2026-0208-01", "HR-2026-0208", "YP-2026-0208-01", "钢筋试件", "HRB400E", "2026-12-12T15:10:00+00:00"),
    ]
    for sid, rid, code, name, grade, created in samples:
        session.add(sample_row(sid, rid, code, name, grade, created))
    # ---- 检测记录四行（写入域对照底料；统计域边界判读用——test_records
    #      不进仪表盘任何一项指标，run 脚本以「写入后统计不变」验证这一边界）----
    records = [
        ("TR-CH19-0001", "S-2026-0201-01", "34.2 MPa", "pass"),
        ("TR-CH19-0002", "S-2026-0203-01", "610 MPa", "fail"),
        ("TR-CH19-0003", "S-2026-0202-01", "24.6 MPa", None),   # 录入完成未判定
        ("TR-CH19-0004", "S-2026-0204-01", "28.0 MPa", None),   # 未判定（result 列 NOT NULL，结果必录）
    ]
    for i, (trid, sid, result, verdict) in enumerate(records):
        created = f"2026-12-1{1 + i}T10:00:00+00:00"
        session.add(TestRecords(
            id=trid, tenant_id=TENANT, sample_id=sid,
            parameter_code="PM-CONCRETE-COMPRESS", standard_code="ST-GB50081",
            requirement_code=None, requirement="统计面种子记录（判读底数）",
            result=result, verdict=verdict, created_at=created, updated_at=created,
        ))


def main() -> int:
    admin = create_engine(ADMIN_URL)
    sql_exec(admin, f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')
    sql_exec(admin, f'CREATE DATABASE "{DB}"')
    admin.dispose()

    engine = create_engine(DB_URL, pool_pre_ping=True)
    # 冻结 tag 实码 Base.metadata.create_all：表结构与 case 仓 v0.1.6-20261210 逐字一致
    # （ch15 conftest scratch_engine 同款配方；25 张表全建，种子只填统计面+写入域前置件）
    Base.metadata.create_all(engine)
    now_utc_iso = datetime.now(UTC).isoformat()
    today_local = date.today().isoformat()
    with Session(engine) as session:
        seed(session)
        session.commit()

    lines = [
        "===== ch019 章级验证库 schema 收口 =====",
        "date: 2026-12-17",
        f"database: {DB} @ {HOST}:{PORT} (embedded-postgres, postgres/postgres)",
        "schema source: 冻结 tag v0.1.6-20261210 entities.py Base.metadata.create_all（conftest.py 同款配方）",
        "seed design: receipts 8 行（状态七态/类别四档/结果三态/报告编号有无）+ samples 8 + contracts 3"
        " + test_records 4（pass/fail/未判两行）+ 字典与专业前置件",
        f"today basis: created_at_utc_date={now_utc_iso[:10]} test_start_date_local_date={today_local}",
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
    for path in (WORK_DIR + r"\ch19-db-schema.txt", RECEIPTS_DIR + r"\ch19-db-schema.txt"):
        with open(path, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    print("schema receipt ->", WORK_DIR + r"\ch19-db-schema.txt")
    print("schema receipt ->", RECEIPTS_DIR + r"\ch19-db-schema.txt")

    # 期望统计快照（run 脚本断言的唯一事实源；与冻结口径逐项手算底数同源）。
    # today_test_count=2 的前提是「种子日=运行日」——run 脚本校验本件日期，
    # 跨日运行即 FAIL 并提示重跑 seed（诚实失败，不静默改断言）
    state = {
        "seed_date_utc": now_utc_iso[:10],
        "seed_date_local": today_local,
        "expected_dashboard": {
            "contract_count": 3,
            "sample_count": 8,
            "receipt_count": 8,
            "report_count_by_status": {"draft": 4, "reviewing": 2, "issued": 2},
            "pending_task_count": 4,
            "today_test_count": 2,
            "qualified_rate_by_material": {
                "concrete": {"total": 3, "pass": 1, "rate": 0.333},
                "rebar": {"total": 3, "pass": 2, "rate": 0.667},
                "sand": {"total": 1, "pass": 1, "rate": 1.0},
            },
            "report_output_by_status": {"generated": 3, "pending": 2, "issued": 2},
            "funnel_by_stage": {
                "pending_collect": 1, "received": 1, "testing": 1,
                "reporting": 1, "reviewing": 2, "issued": 2,
            },
        },
        "expected_summary_rn01_order": ["WT-2026-0207", "WT-2026-0202", "WT-2026-0201"],
        "expected_categories": ["RN-01", "RN-02", "RN-03", "RN-04"],
    }
    state_path = WORK_DIR + r"\ch19-seed-state.json"
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("seed state ->", state_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
