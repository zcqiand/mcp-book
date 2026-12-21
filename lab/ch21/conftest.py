"""ch21 工具层测试装配（第 21 章示例）。

测试栈（version-lock.json 冻结口径）：pytest 9.1.1 + pytest-asyncio 1.5.0
（pytest-asyncio 为 planned_introductions ch21 项，2026-12-17 实测登记后安装）。

装配范式镜像冻结 tag v0.1.6-20261210 tests/conftest.py 的三件结构：
1. session 级 scratch 构库 fixture：DROP IF EXISTS WITH (FORCE) → CREATE →
   冻结 tag 实码 Base.metadata.create_all → 种子 → yield → dispose。
   库名换 lab_ch21_verify，服务器是本机 embedded-postgres 127.0.0.1:54321
   （铁律：共享/生产 PG 只读零创建——本装配只碰 54321 实例）。
2. fail-fast 分两层：env DATABASE_URL 在本文件顶部注入（工具模块 import 期
   就要读它构造 SessionLocal——连接是懒的，收集期不会真连，所以收集
   collect-only 仍零 DB 触碰，与冻结 tag「fail-fast 在 fixture 内不在
   import 期」的考量同构）；库真不可达的失败发生在首个真连的测试内。
3. 测试级隔离选「函数级行清理」而非事务回滚式：工具函数内部自开
   session/事务（SessionLocal 是工具模块的模块级独立连接池），测试外层
   连接上的事务回滚覆盖不到工具自管连接——回滚式隔离形同虚设；行清理按
   已知主键删（TR-CH21-% 前缀）+ 种子行复位，断言可对账、失败可见。

import 路径处理：sys.path 注入（非复制式）——ch17/ch18 工具文件是按章
独立交付的单文件示例（书稿口径「单文件可跑」，不是包），复制一份到 ch21
会造成两份真相随时间漂移（改了 ch17 忘了副本）；注入只读引用，不改
ch17/ch18/ch20 任何既有文件。冻结 tag src 快照放最前：entities 与
impl.config 的唯一来源，禁 checkout/改文件。

运行方式（mcp-book 仓根）：python -X utf8 -m pytest lab/ch21 -v（虚拟环境需 mcp==2.3.0、fastapi、sqlalchemy、pytest==9.1.1、pytest-asyncio==1.5.0；家族实体模块 import 链要 fastapi）
依赖版本：mcp==2.3.0 / SQLAlchemy 2.1.1 / python 3.11 / pytest 9.1.1 / pytest-asyncio 1.5.0
实测回执：output/xr-know-027/_work/receipts/ch21-pytest-run.txt
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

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


def _sql_exec(engine: Engine, statement: str) -> None:
    """DDL 专用（CREATE/DROP DATABASE 不能进事务块）：AUTOCOMMIT 直发（冻结 tag conftest 同款）。"""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(statement))


def _seed(engine: Engine) -> None:
    """主链种子：逐行镜像 ch18/_work/seed_db.py（合同 3 / 委托单 4 / 样品 8 /
    字典四件 / 检测记录 2 行），数据形状与 ch17/18 实测回执口径完全一致——
    查询与写入测试共用同一份种子，读数跨章可比。"""
    # 放在函数内 import：延迟到 fixture 真要构库时才拉实体模块
    from lab_management_system_fastapi.entities import (
        Contracts,
        InspectionParameters,
        InspectionReportNames,
        InspectionSpecialties,
        InspectionStandards,
        SampleReceipts,
        Samples,
        TestRecords,
    )

    from sqlalchemy.orm import Session

    t_dict = "2026-09-30T08:00:00+00:00"  # 字典基准时刻（ch15 conftest 同款口径）
    with Session(engine) as session:
        # ---- 字典四件（test_records 外键靶子 + 委托单类别）----
        session.add(InspectionSpecialties(
            code="SP-01", official_no="OF-01", name="混凝土结构检测",
            is_official=True, enabled=True, sort_order=1,
            created_at=t_dict, updated_at=t_dict,
        ))
        session.add(InspectionReportNames(
            code="RN-01", name="混凝土抗压强度检测报告", full_name="检测报告（2026）抗字第0001号",
            template_path="templates/compression.docx", summary_name="抗压汇总",
            ext_fields=[], description=None, sort_order=1, created_at=t_dict, updated_at=t_dict,
        ))
        session.add(InspectionReportNames(
            code="RN-02", name="钢筋试件拉伸检测报告", full_name=None,
            template_path=None, summary_name=None,
            ext_fields=[], description=None, sort_order=2, created_at=t_dict, updated_at=t_dict,
        ))
        session.add(InspectionParameters(
            code="PM-CONCRETE-COMPRESS", name="混凝土抗压强度", raw_name="混凝土抗压强度",
            canonical_name="混凝土抗压强度", aliases=[], source_type="official",
            sort_order=1, created_at=t_dict, updated_at=t_dict,
            method_text="GB/T 50081 标准试块抗压", unit="MPa",
        ))
        session.add(InspectionStandards(
            code="ST-GB50081", name="混凝土物理力学性能试验方法标准", status="active",
            sort_order=1, created_at=t_dict, updated_at=t_dict, version="2019",
        ))
        # ---- 合同三份 ----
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
        # ---- 委托单四张（flow_status 覆盖流转链四态）----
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
        # ---- 样品八件（S-2026-0104-01 留作登记工具写入靶位，不预占检测记录）----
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
        # ---- 检测记录两行（TR-SEED-0001 已判定 pass 供幂等/冲突；TR-SEED-0002 未判定供流转）----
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
        session.commit()


@pytest.fixture(scope="session")
def verify_db() -> Iterator[Engine]:
    """session 级构库 fixture（冻结 tag conftest scratch_engine 同款配方）。

    收工不 DROP：库保留在盘上供 ch21-db-schema.txt 收口读数（ch18/19/20
    同款收口形态；下一轮重跑会被本 fixture 的 DROP IF EXISTS 先清场）。
    """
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
