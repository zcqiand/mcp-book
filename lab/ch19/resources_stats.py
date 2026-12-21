"""统计报表 resources 层：把仪表盘统计与报告汇总接到真实库（第 19 章示例）。

资源面（URI 挂 stats:// 一族，形态判据沿第 13 章：静态资源固定 URI、
模板资源 {占位符} 地址模式，由 SDK 按注册串字面自动判定）：
- stats://dashboard                    静态资源，仪表盘统计全量（GET /api/summary/stats 口径）
- stats://categories                   静态资源，委托单在册报告类别索引（模板地址的取值参考）
- stats://summary/{category_code}      模板资源，报告汇总行集（GET /api/summary 口径，
                                       category 过滤；ALL=不过滤，镜像 isBlank→ALL）

「复用仓内还是另起」的答案（与第 17/18 章同款，落在 import 链上）：
- 实体：import 冻结 tag 实码 lab_management_system_fastapi.entities 的
  Contracts/SampleReceipts/Samples/InspectionReportNames，禁另起 ORM；
- 统计口径：逐格镜像冻结 tag v0.1.6-20261210 impl/summary_impl.py 的
  getDashboardStats/summary_get_report_summary（分桶、关键词、舍入、时区基准
  一项不差），禁自造口径；差异只有两处且都在资源层职责内——①无鉴权上下文，
  租户取模块常量占位（token 面在第 14 章）；②业务字段名 snake_case
  （双轨口径：结构性字段归协议，业务数据字段 snake_case，ch006 实测口径），
  renderRow 六键的取值语义（全 str、null→""）逐格保留，仅键面由 wire 驼峰
  改为 snake_case，列键与行键保持一致。
- 会话：复用家族三件套（normalize_database_url 方言归一 + pool_pre_ping +
  sessionmaker(expire_on_commit=False)），与组合根 app.py 逐行同构；
- 时间戳：镜像家族 impl/inspection_support.now_iso 的输出口径，但不直接
  import——该函数所在模块的 import 链经 impl/context.py 拖进 fastapi，
  resources 层的 venv 不装 Web 框架（第 17 章同款取舍）。

为何读取时现查（本章主题「数据新鲜度与读取时机」的实码落点）：
    资源函数体内不做任何缓存——每次 resources/read 都开新会话现查库。
    统计数的真相源是数据库，读取时机归应用编排：应用什么时候读，就读到
    什么时候的库态。缓存一份「快照」等于把新鲜度的控制权从读取方挪到
    server 进程手里，与 resource「按地址取用当下数据」的语义相悖；
    实测面（lab/ch19/_work/resource_run.py）用「读→业务侧写入→再读」
    对照验证这一承诺：两读之间落库一笔，再读数值即变。

运行前置（在 mcp-book 仓根）：
    1. 案例仓 lab-management-system-fastapi（tag v0.1.6-20261210）快照 src
       已加入 PYTHONPATH（import 的就是这套实码）；
    2. env DATABASE_URL 指向可连的 PostgreSQL（fail-fast，禁默认值兜底）。
运行方式：
    .venv/Scripts/python.exe lab/ch19/resources_stats.py
stdio 传输下本文件自身不产生输出——server 的「输出」就是协议报文，
用 lab/ch19/_work/resource_run.py（回执）拉起验证。

依赖版本（version-lock.json 冻结口径）：
    mcp==2.3.0（spec revision 2026-07-28）/ SQLAlchemy 2.1.1 / python 3.11
实测回执：output/xr-know-027/_work/receipts/ch19-resource-run.txt
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import json
import math
import os
from datetime import UTC, date, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from lab_management_system_fastapi.entities import (
    Contracts,
    InspectionReportNames,
    SampleReceipts,
    Samples,
)
from lab_management_system_fastapi.impl.config import normalize_database_url
from mcp.server import MCPServer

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

# 「ALL」特殊值 = 不按 category 过滤（summary_impl._CATEGORY_ALL 镜像）
_CATEGORY_ALL = "ALL"

# 报告名称 summaryName → 材料类型关键词（summary_impl._MATERIAL_KEYWORDS
# 逐格镜像：列表序 = springboot LinkedHashMap 序，首命中即停）
_MATERIAL_KEYWORDS: list[tuple[str, list[str]]] = [
    ("concrete", ["混凝土", "水泥"]),
    ("rebar", ["钢筋", "钢材", "焊接", "机械连接", "连接"]),
    ("sand", ["砂", "碎（卵）石", "轻集料", "颗粒级配"]),
]

# 汇总列（summary_impl._SUMMARY_COLUMNS 镜像）：键面 snake_case（资源层
# 业务字段口径），label 逐字保留；键序 = 冻结实码 LinkedHashMap 列序
_SUMMARY_COLUMNS: list[dict[str, str]] = [
    {"key": "commission_code", "label": "委托编号"},
    {"key": "category_code", "label": "报告类别"},
    {"key": "project_name", "label": "工程名称"},
    {"key": "flow_status", "label": "流程状态"},
    {"key": "result", "label": "结论"},
    {"key": "report_code", "label": "报告编号"},
]


def _now_iso() -> str:
    """家族 inspection_support.now_iso 的镜像（UTC ISO_OFFSET 形，+00:00 后缀）。

    资源层只读不写，本函数不落任何字段；保留它是因为「今日」统计的比较
    基准必须与数据写入侧同钟——created_at 由家族 now_iso 产出（UTC ISO），
    这里取同一时钟的日期前缀做桶判断，两侧行的可比性才有据可依。
    """
    return datetime.now(UTC).isoformat()


def _summary_rows(session, tenant: str, category: str, date_from: str = "", date_to: str = "") -> list:
    """summary_impl._summary_rows 逐格镜像：tenant 等值 + 类别/日期界 + 排序。

    日期界空串=无界（实码 null→"" 口径）；commission_date 是 Text 列，
    字典序即日期序；排序键 summary 专用（commission_date DESC +
    commission_code），不是 receipts list 的 updated_at DESC。
    """
    q = session.query(SampleReceipts).filter(SampleReceipts.tenant_id == tenant)
    if category != _CATEGORY_ALL:
        q = q.filter(SampleReceipts.category_code == category)
    if date_from != "":
        q = q.filter(SampleReceipts.commission_date >= date_from)
    if date_to != "":
        q = q.filter(SampleReceipts.commission_date <= date_to)
    return list(
        q.order_by(SampleReceipts.commission_date.desc(), SampleReceipts.commission_code).all()
    )


def _render_row(r) -> dict[str, str]:
    """renderRow 镜像（键面 snake_case）：六键全 str、null→""。

    result/flow_status 取 wire 值原样下发，不做码表翻译——翻译是展示层
    的事，统计资源只搬运库内事实。
    """
    return {
        "commission_code": r.commission_code or "",
        "category_code": r.category_code or "",
        "project_name": r.project_name or "",
        "flow_status": r.flow_status or "",
        "result": r.result or "",
        "report_code": r.report_code or "",
    }


def _material_of(category_code: str | None, summary_name_by_code: dict[str, str]) -> str | None:
    """summary_impl._material_of 逐格镜像：码表全量预载后内存匹配。

    逐条查库是 N+1，冻结实码注释明令禁止回退——所以字典一次全查，
    内存里按关键词首命中定材料。
    """
    if category_code is None:
        return None
    summary_name = summary_name_by_code.get(category_code, "")
    for material, keywords in _MATERIAL_KEYWORDS:
        for keyword in keywords:
            if keyword in summary_name:
                return material
    return None


def _rate(passed: int, total: int) -> float:
    """Math.round(pass/total*1000)/1000.0 半上镜像（floor(x+0.5)）。

    不用 Python 内建 round：那是银行家舍入（round(0.5)=0），与家族
    Java 侧 Math.round 语义在 .5 边界上相反——合格率差一格就是口径分叉。
    """
    if total <= 0:
        return 0.0
    return math.floor(passed / total * 1000 + 0.5) / 1000.0


def _dashboard_payload(tenant: str) -> dict[str, object]:
    """getDashboardStats 全量镜像（I03/I04 扩展段），返回 snake_case 载荷。

    读取时现查：每次调用开新会话，统计数是「这一刻」的库态，不是
    server 启动时的快照。统计域是委托单（SampleReceipts）——检测记录
    （test_records）不进任何一项指标，这是冻结实码的口径边界。
    """
    today_utc = _now_iso()[:10]  # 与 summary_impl datetime.now(UTC).date().isoformat() 同钟同值
    today_local = date.today().isoformat()
    with SessionLocal() as session:
        receipts = _summary_rows(session, tenant, _CATEGORY_ALL)
        # filter(tenantId, "", null).size() 镜像 = tenant 全计数（无类别/日期界）
        contract_count = session.query(Contracts).filter(Contracts.tenant_id == tenant).count()
        sample_count = session.query(Samples).filter(Samples.tenant_id == tenant).count()

        def n(*stages: str) -> int:
            # 分桶按 flow_status 白名单点数（实码 sum(...) in stages 同构），
            # 不用 GROUP BY：六桶映射有交叉（data_entry 拆 testing/reporting），
            # 内存一遍循环比六条 SQL 更贴近实码形态
            return sum(1 for r in receipts if r.flow_status in stages)

        draft = n("receiving", "task_assignment", "data_entry")
        reviewing = n("review", "approval")
        issued = n("issuance", "archived")
        pending = n("task_assignment", "data_entry", "review")

        # todayTestCount：created_at 或 test_start_date 以「今日」为前缀。
        # 双钟口径（2026-12-10 时区窗翻案镜像）：created_at 存 UTC ISO 配
        # UTC 今日；test_start_date 是用户录入的业务日历日配本机今日。
        # 修前两串都配本机今日，+0800 机器 00:00-08:00 窗内 created_at 桶必漏计
        today_test_count = sum(
            1
            for r in receipts
            if (r.created_at or "").startswith(today_utc)
            or (r.test_start_date or "").startswith(today_local)
        )

        # 码表全量预载：springboot findAll 镜像（无 tenant 过滤，同款语义）
        summary_name_by_code: dict[str, str] = {}
        for rn in session.query(InspectionReportNames).all():
            summary_name_by_code[rn.code] = rn.summary_name or ""

        mat_total: dict[str, int] = {"concrete": 0, "rebar": 0, "sand": 0}
        mat_pass: dict[str, int] = {"concrete": 0, "rebar": 0, "sand": 0}
        for r in receipts:
            material = _material_of(r.category_code, summary_name_by_code)
            if material is None:
                # 类别对不上任何材料关键词（或 summary_name 为空）整行落榜，
                # 不进 total 也不进 pass——「未知材料」不是 0% 合格
                continue
            mat_total[material] += 1
            if r.result == "pass":
                # 只认 result=="pass"：None（未录）与 fail 同落不合格侧
                mat_pass[material] += 1

        return {
            "contract_count": int(contract_count),
            "sample_count": int(sample_count),
            "receipt_count": len(receipts),
            "report_count_by_status": {"draft": draft, "reviewing": reviewing, "issued": issued},
            "pending_task_count": pending,
            "today_test_count": today_test_count,
            "qualified_rate_by_material": {
                material: {"total": mat_total[material], "pass": mat_pass[material],
                           "rate": _rate(mat_pass[material], mat_total[material])}
                for material in ("concrete", "rebar", "sand")
            },
            "report_output_by_status": {
                # generated=reportCode 非空（含已生成未签发）；pending=reviewing 桶；
                # issued=issuance+archived 桶（实码三行镜像）
                "generated": sum(1 for r in receipts if r.report_code is not None),
                "pending": reviewing,
                "issued": issued,
            },
            "funnel_by_stage": {
                "pending_collect": n("receiving"),
                "received": n("task_assignment"),
                "testing": sum(1 for r in receipts
                               if r.flow_status == "data_entry" and r.report_code is None),
                "reporting": sum(1 for r in receipts
                                 if r.flow_status == "data_entry" and r.report_code is not None),
                "reviewing": reviewing,
                "issued": issued,
            },
        }


def _summary_payload(tenant: str, category_code: str, date_from: str = "", date_to: str = "") -> dict[str, object]:
    """summary_get_report_summary 镜像：isBlank→ALL + 行集渲染。

    模板命中但业务无数据返回空行集而非协议错误（第 13 章 R6 口径：
    模板匹配成功就是一次成功读取，业务空态走提示文本）。
    """
    cat = _CATEGORY_ALL if category_code is None or category_code.strip() == "" else category_code
    with SessionLocal() as session:
        rows = _summary_rows(session, tenant, cat, date_from, date_to)
        payload: dict[str, object] = {
            "summary_name": f"报告汇总（{cat}）",
            "columns": _SUMMARY_COLUMNS,
            "rows": [_render_row(r) for r in rows],
        }
        if not rows:
            payload["note"] = f"类别 {cat} 下暂无委托单（业务空态，非协议错误）"
        return payload


def _categories_payload(tenant: str) -> dict[str, object]:
    """在册报告类别索引：模板地址 stats://summary/{category_code} 的取值参考。

    类别集合取当前租户委托单的 distinct category_code（在册口径），名称
    从报告名称码表补全（码表全量预载同款，无 tenant 过滤）——客户端先读
    本资源再拼模板地址，就不必逐个类别试读。
    """
    with SessionLocal() as session:
        summary_name_by_code: dict[str, str] = {}
        report_name_by_code: dict[str, str] = {}
        for rn in session.query(InspectionReportNames).all():
            summary_name_by_code[rn.code] = rn.summary_name or ""
            report_name_by_code[rn.code] = rn.name or ""
        used = {r.category_code for r in _summary_rows(session, tenant, _CATEGORY_ALL)
                if r.category_code is not None}
        return {
            "categories": [
                {
                    "category_code": code,
                    "report_name": report_name_by_code.get(code, ""),
                    "summary_name": summary_name_by_code.get(code, ""),
                }
                for code in sorted(used)
            ]
        }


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
