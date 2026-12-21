# 用途：ch019 统计 resources 最小 MCP 客户端实测——stdio 拉起 lab/ch19/resources_stats.py，
#       逐发 resources/read：清单（静态 2 + 模板 1）/ dashboard 首读（冷）与热读（无写入对照）/
#       categories / summary 模板（RN-01 行序、ALL 全量、未知类别业务空态）/
#       时机对照实验两段：EXP-1 写 test_records 后统计不变（统计域边界）、
#       EXP-2 业务侧落一笔委托单后统计即变（receipt_count/draft/材料桶/今日桶）/
#       错误面：读未注册 URI 得 -32602（ch13 R7 口径），
#       每发计时（perf_counter，毫秒），期望值以 seed_db.py 落的 ch19-seed-state.json 为唯一事实源，
#       产出回执 ch19-resource-run.txt（两处落盘）
# 输入：无命令行参数；库连接与冻结仓 src 路径在下方常量；运行前置 = 先跑 seed_db.py（同日）
# Output：stdout 全文（调用方重定向进回执）+ lab/ch19/_work/ch19-resource-run.txt
#         + 项目 _work/receipts/ch19-resource-run.txt；确定性（同日重跑同输出）
# 复用提示：仅本章一次性；重跑前先跑 seed_db.py 重建种子（EXP 写入会污染底数）；禁碰 lab_ch15/17/18_verify
import asyncio
import json
import os
import sys
import time
from datetime import UTC, date, datetime
from importlib import metadata

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# 冻结仓 src（只读 import）：EXP 段业务侧写入要用家族实体构造 ORM 行
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"
sys.path.insert(0, FROZEN_SRC)

from mcp import Client, StdioServerParameters  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "resources_stats.py")
STATE_PATH = os.path.join(HERE, "ch19-seed-state.json")
RECEIPTS = [
    os.path.join(HERE, "ch19-resource-run.txt"),
    r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch19-resource-run.txt",
]

# 验证库：只碰本机 127.0.0.1:54321 的 lab_ch19_verify（铁律：共享/生产 PG 零接触）
# 客户端直连串显式带 +psycopg2（裸 postgresql:// 会被 SQLAlchemy 2.x 路由到未装的 psycopg3）
DB_URL = "postgresql+psycopg2://postgres:postgres@127.0.0.1:54321/lab_ch19_verify"
SERVER_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch19_verify"

with open(STATE_PATH, encoding="utf-8") as f:
    STATE = json.load(f)
EXPECTED = STATE["expected_dashboard"]

WRITE_ENGINE = create_engine(DB_URL)


def server_params() -> StdioServerParameters:
    # 全量继承父环境再覆写：Windows 子进程缺 SystemRoot 等系统变量会起不来
    env = {**os.environ, "DATABASE_URL": SERVER_DB_URL, "PYTHONPATH": FROZEN_SRC}
    return StdioServerParameters(
        command=sys.executable,
        args=[os.path.abspath(SERVER)],
        env=env,
        cwd=os.path.abspath(os.path.join(HERE, "..", "..", "..")),
    )


RUN_LOG: list[str] = []


def log(line: str) -> None:
    print(line)
    RUN_LOG.append(line)


def judge(label: str, expected, actual, ok_flags: list) -> bool:
    """预期 vs 实际逐行裁决：一行一个断言，FAIL 不中断（回执要完整读数）。"""
    passed = expected == actual
    if not passed:
        ok_flags.append(False)
    log(f"{label}> 预期 {expected!r}  实际 {actual!r}  {'PASS' if passed else 'FAIL'}")
    return passed


async def timed_read(client: Client, label: str, uri: str, ok_flags: list) -> dict:
    """发一发 resources/read（cache_mode=bypass：读数全部直达 server 现查，
    客户端缓存不参与——本章验证的就是「读取时现查」承诺，缓存命中会让
    时机对照实验出现假阴性），返回解析后的 JSON 载荷并记录耗时。"""
    t0 = time.perf_counter()
    result = await client.read_resource(uri, cache_mode="bypass")
    ms = (time.perf_counter() - t0) * 1000
    block = result.contents[0]
    log(f"{label}> resources/read {uri}  mime={block.mime_type}  耗时 {ms:.1f} ms")
    payload = json.loads(block.text)
    log(f"{label}> 载荷: {json.dumps(payload, ensure_ascii=False)}")
    if not isinstance(payload, dict):
        judge(label, "dict", type(payload).__name__, ok_flags)
    return payload


def insert_test_record(record_id: str, sample_id: str) -> None:
    """EXP-1：业务侧直写一笔检测记录（客户端独立通道，不经 MCP 面）。"""
    from lab_management_system_fastapi.entities import TestRecords

    now = datetime.now(UTC).isoformat()
    with WRITE_ENGINE.begin() as conn:
        conn.execute(
            TestRecords.__table__.insert().values(
                id=record_id, tenant_id="TENANT-001", sample_id=sample_id,
                parameter_code="PM-CONCRETE-COMPRESS", standard_code="ST-GB50081",
                requirement="EXP-1 时机对照写入（客户端直写）", result="30.1 MPa",
                verdict=None, created_at=now, updated_at=now,
            )
        )


def insert_receipt() -> None:
    """EXP-2：业务侧直落一笔委托单（receiving 态、今日 created_at、concrete 类）。"""
    from lab_management_system_fastapi.entities import SampleReceipts

    now = datetime.now(UTC).isoformat()
    row = SampleReceipts(
        id="HR-2026-0209", contract_id="HC-2026-0201", commission_code="WT-2026-0209",
        commission_date=now[:10], category_code="RN-01", received_by="李芳",
        sample_source="工地搅拌站取样", test_category="委托检测", flow_status="receiving",
        flow_history=[{"stage": "receiving", "at": now, "by": "EXP-2"}],
        result=None, report_code=None, test_start_date=None,
        created_at=now, updated_at=now,
        tenant_id="TENANT-001", project_name="滨江花园二期", client_unit="城建三局",
    )
    # 家族实体 ORM 单元工作区直写（lesson：零值字段全量显式赋值，不指望 DB DEFAULT）
    from lab_management_system_fastapi.impl.config import normalize_database_url

    engine = create_engine(normalize_database_url(DB_URL))
    with Session(engine) as session, session.begin():
        session.add(row)
    engine.dispose()


def db_count(table: str) -> int:
    from sqlalchemy import text

    with WRITE_ENGINE.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()


def stable(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


async def main() -> int:
    log("===== ch019 统计 resources 实测回执 =====")
    log("date: 2026-12-17")
    log("case repo: lab-management-system-fastapi @ v0.1.6-20261210（冻结快照只读 import）")
    log("database: lab_ch19_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)")
    log(f"python: {sys.version.split()[0]}")
    for pkg in ("mcp", "sqlalchemy", "psycopg2-binary"):
        log(f"dep: {pkg}=={metadata.version(pkg)}")
    log(f"seed state: {STATE_PATH}")
    log(f"resources face: stats://dashboard / stats://categories / stats://summary/{{category_code}}")

    ok_flags: list = []
    # 同日门：today_test_count=2 的期望锚在「种子日=运行日」上，跨日读数必然漂移
    today_utc = datetime.now(UTC).date().isoformat()
    today_local = date.today().isoformat()
    judge("DATE", STATE["seed_date_utc"], today_utc, ok_flags)
    judge("DATE", STATE["seed_date_local"], today_local, ok_flags)

    async with Client(server_params()) as client:
        # ---- LIST：资源清单（静态 2 + 模板 1，形态由 SDK 按注册串字面判定）----
        listing = await client.list_resources()
        uris = sorted(r.uri for r in listing.resources)
        judge("LIST", "['stats://categories', 'stats://dashboard']", repr(uris), ok_flags)
        templates = await client.list_resource_templates()
        judge("LIST-TPL", "['stats://summary/{category_code}']",
              repr(sorted(t.uri_template for t in templates.resource_templates)), ok_flags)

        # ---- READ-1 dashboard 首读（冷）：载荷与 seed-state 期望逐键相等 ----
        p1 = await timed_read(client, "READ-1", "stats://dashboard", ok_flags)
        judge("READ-1", stable(EXPECTED), stable(p1), ok_flags)

        # ---- READ-2 categories：在册类别索引（模板地址取值参考）----
        p2 = await timed_read(client, "READ-2", "stats://categories", ok_flags)
        judge("READ-2", str(STATE["expected_categories"]),
              str([c["category_code"] for c in p2.get("categories", [])]), ok_flags)

        # ---- READ-3 summary/RN-01：行序 = commission_date DESC + commission_code ----
        p3 = await timed_read(client, "READ-3", "stats://summary/RN-01", ok_flags)
        judge("READ-3", str(STATE["expected_summary_rn01_order"]),
              str([r["commission_code"] for r in p3.get("rows", [])]), ok_flags)
        judge("READ-3", 3, len(p3.get("rows", [])), ok_flags)
        # renderRow 镜像：六键全 str、null→""（R2 result 为 NULL → ""）
        r2row = next((r for r in p3["rows"] if r["commission_code"] == "WT-2026-0202"), {})
        judge("READ-3", "", r2row.get("result", "missing"), ok_flags)
        judge("READ-3", ["commission_code", "category_code", "project_name", "flow_status", "result", "report_code"],
              list(r2row.keys()), ok_flags)

        # ---- READ-4 summary/ALL：全量 8 行（ALL=不过滤镜像）----
        p4 = await timed_read(client, "READ-4", "stats://summary/ALL", ok_flags)
        judge("READ-4", 8, len(p4.get("rows", [])), ok_flags)
        judge("READ-4", "报告汇总（ALL）", p4.get("summary_name"), ok_flags)

        # ---- READ-5 未知类别：业务空态返回提示文本而非协议错误（ch13 R6 口径）----
        p5 = await timed_read(client, "READ-5", "stats://summary/RN-404", ok_flags)
        judge("READ-5", True, "暂无委托单" in p5.get("note", ""), ok_flags)
        judge("READ-5", 0, len(p5.get("rows", [])), ok_flags)

        # ---- READ-6 dashboard 热读（READ-1 后零写入）：两读载荷逐字相同——
        #      「数据无变化对照」+ 首读/热读耗时对照；payload 相等同时证明
        #      server 侧没有缓存旧快照也没有缓存新快照之外的不一致 ----
        p6 = await timed_read(client, "READ-6", "stats://dashboard", ok_flags)
        judge("READ-6", stable(p1), stable(p6), ok_flags)

        # ---- EXP-1：业务侧写一笔检测记录 → 统计不变（统计域=委托单域边界）----
        before_tr = db_count("test_records")
        insert_test_record("TR-CH19-EXP1", "S-2026-0205-01")
        after_tr = db_count("test_records")
        log(f"EXP-1> 业务侧直写 test_records: {before_tr} -> {after_tr} 行（TR-CH19-EXP1）")
        p7 = await timed_read(client, "EXP-1", "stats://dashboard", ok_flags)
        judge("EXP-1", stable(p1), stable(p7), ok_flags)
        log("EXP-1> 判读: test_records 不进仪表盘任何一项指标（冻结实码口径边界），写入后统计零变化")

        # ---- EXP-2：业务侧落一笔委托单（receiving/今日/concrete）→ 统计即变 ----
        # 期望增量（手算）：receipt_count 8→9、draft 4→5、pending_collect 1→2、
        # today_test_count 2→3（created_at=此刻 UTC）、concrete total 3→4 且
        # pass 不变 → rate 0.333→0.25（半上舍入 floor(250+0.5)/1000 镜像）
        before_rc = db_count("sample_receipts")
        insert_receipt()
        after_rc = db_count("sample_receipts")
        log(f"EXP-2> 业务侧直写 sample_receipts: {before_rc} -> {after_rc} 行（HR-2026-0209 receiving 态）")
        p8 = await timed_read(client, "EXP-2", "stats://dashboard", ok_flags)
        judge("EXP-2", 9, p8["receipt_count"], ok_flags)
        judge("EXP-2", 5, p8["report_count_by_status"]["draft"], ok_flags)
        judge("EXP-2", 2, p8["funnel_by_stage"]["pending_collect"], ok_flags)
        judge("EXP-2", EXPECTED["today_test_count"] + 1, p8["today_test_count"], ok_flags)
        judge("EXP-2", {"total": 4, "pass": 1, "rate": 0.25},
              p8["qualified_rate_by_material"]["concrete"], ok_flags)
        log("EXP-2> 判读: 同一 URI 无需重新发现，再读即得新值——数据新鲜度由读取时机决定，"
            "server 不持快照（读取时现查实码承诺成立）")

        # ---- EXP-2 续：模板资源同读即新（RN-01 行集 3→4，新行居首）----
        p9 = await timed_read(client, "EXP-2", "stats://summary/RN-01", ok_flags)
        judge("EXP-2", 4, len(p9.get("rows", [])), ok_flags)
        judge("EXP-2", "WT-2026-0209", p9["rows"][0]["commission_code"], ok_flags)
        p10 = await timed_read(client, "EXP-2", "stats://summary/ALL", ok_flags)
        judge("EXP-2", 9, len(p10.get("rows", [])), ok_flags)

        # ---- 错误面：读未注册 URI → -32602 Unknown resource（ch13 R7 口径）----
        try:
            await client.read_resource("stats://nope", cache_mode="bypass")
            judge("ERR-FACE", "-32602 raised", "no exception", ok_flags)
        except Exception as exc:  # noqa: BLE001
            code = getattr(getattr(exc, "error", None), "code", None)
            log(f"ERR-FACE> 异常类型: {type(exc).__name__}  code: {code}  message: {exc}")
            actual = code if code is not None else (-32602 if "-32602" in str(exc) else None)
            judge("ERR-FACE", -32602, actual, ok_flags)

    ok = not ok_flags
    log("PASS> 资源清单/四路读取/无变化对照/时机对照两段/错误面 全部符合预期"
        if ok else "FAIL> 存在不符合预期的读数")
    for path in RECEIPTS:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(RUN_LOG) + "\n")
    print("receipt ->", RECEIPTS[0])
    print("receipt ->", RECEIPTS[1])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
