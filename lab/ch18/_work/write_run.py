# 用途：ch018 写入 tools 最小 MCP 客户端实测——stdio 拉起 lab/ch18/tools_sample_write.py，
#       逐发 tools/call：正常登记 / 重复登记幂等对照 / 正常流转 / 同值幂等流转 /
#       异值流转拒绝 / 故意失败回滚（P001 受控构造）/ 非法参数 / 查无记录，
#       每发写域调用前后直接查库取 test_records 行数对照（客户端独立计数，不信工具自述），
#       逐发计时（perf_counter，毫秒），产出回执 ch18-write-run.txt
# 输入：无命令行参数；库连接与冻结仓 src 路径在下方常量；运行前置 = 先跑 seed_db.py
# Output：stdout 全文（调用方重定向进回执）+ _work/receipts/ch18-write-run.txt；确定性（同输入同输出）
# 复用提示：仅本章一次性；重跑前先跑 seed_db.py 重建种子；禁碰 lab_ch15/17_verify
import asyncio
import json
import os
import sys
import time
from importlib import metadata

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from mcp import Client, StdioServerParameters
from sqlalchemy import create_engine, text

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "tools_sample_write.py")
RECEIPT = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch18-write-run.txt"

# 验证库：只碰本机 127.0.0.1:54321 的 lab_ch18_verify（铁律：共享/生产 PG 零接触）
# 客户端直连串显式带 +psycopg2：客户端不走家族 config（那是 server 侧的方言归一），
# 裸 postgresql:// 会被 SQLAlchemy 2.x 路由到未安装的 psycopg3
DB_URL = "postgresql+psycopg2://postgres:postgres@127.0.0.1:54321/lab_ch18_verify"
SERVER_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch18_verify"
# server 进程要 import 冻结仓实码（只读）：PYTHONPATH 指向 tag 快照 src
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"

COUNT_ENGINE = create_engine(DB_URL)


def rows_count() -> int:
    """test_records 行数（客户端侧独立计数：库为准，不信工具返回值）。"""
    with COUNT_ENGINE.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM test_records")).scalar_one()


def verdict_of(record_id: str) -> str | None:
    with COUNT_ENGINE.connect() as conn:
        return conn.execute(
            text("SELECT verdict FROM test_records WHERE id = :rid"), {"rid": record_id}
        ).scalar_one_or_none()


def record_exists(record_id: str) -> bool:
    with COUNT_ENGINE.connect() as conn:
        return conn.execute(
            text("SELECT 1 FROM test_records WHERE id = :rid"), {"rid": record_id}
        ).first() is not None


def server_env(database_url: str) -> dict:
    # 全量继承父环境再覆写：Windows 子进程缺 SystemRoot 等系统变量会起不来
    return {**os.environ, "DATABASE_URL": database_url, "PYTHONPATH": FROZEN_SRC}


def params(database_url: str) -> StdioServerParameters:
    # command 用当前解释器：server 与 client 同 venv（mcp==2.3.0 + SQLAlchemy 2.1.1）
    return StdioServerParameters(
        command=sys.executable,
        args=[os.path.abspath(SERVER)],
        env=server_env(database_url),
        cwd=os.path.abspath(os.path.join(HERE, "..", "..", "..")),
    )


def result_digest(result) -> str:
    """把一发 tools/call 的结果压成一行摘要（state 或错误码）。"""
    if result.is_error:
        text_ = result.content[0].text
        # 结构化负载在 message 文本里（ch12 实测形态），还原 error_code
        try:
            payload = json.loads(text_.split(": ", 1)[1])
            return f"ERROR {payload.get('error_code')} retryable={payload.get('retryable')}"
        except (IndexError, json.JSONDecodeError):
            return f"ERROR raw[:80]={text_[:80]!r}"
    sc = result.structured_content
    if isinstance(sc, dict) and "state" in sc:
        rec = sc.get("record") or {}
        return f"OK state={sc['state']} id={rec.get('id')}"
    return "OK"


def payload_of(result) -> dict:
    return json.loads(result.content[0].text.split(": ", 1)[1])


RUN_LOG: list[str] = []


def log(line: str) -> None:
    print(line)
    RUN_LOG.append(line)


def judge(label: str, expected: str, actual: str, ok_flags: list) -> bool:
    """预期 vs 实际逐行裁决：一行一个断言，FAIL 不中断（回执要完整读数）。"""
    passed = expected == actual
    if not passed:
        ok_flags.append(False)
    log(f"{label}> 预期 {expected}  实际 {actual}  {'PASS' if passed else 'FAIL'}")
    return passed


async def timed_call(client: Client, label: str, name: str, arguments: dict):
    t0 = time.perf_counter()
    result = await client.call_tool(name, arguments)
    ms = (time.perf_counter() - t0) * 1000
    log(f"{label}> tools/call {name} args={json.dumps(arguments, ensure_ascii=False)}")
    log(f"{label}> 耗时 {ms:.1f} ms  结果 {result_digest(result)}")
    return result


# 登记请求一（RUN-1 与 RUN-2 用同一份参数：幂等对照的前提就是逐字重发）
REG_ARGS = {
    "record_id": "TR-2026-1217-0001",
    "sample_id": "S-2026-0104-01",
    "parameter_code": "PM-CONCRETE-COMPRESS",
    "standard_code": "ST-GB50081",
    "requirement": "28d 抗压强度 ≥ 25.0 MPa（C25）",
    "result": "27.8 MPa",
}


async def main() -> int:
    log("===== ch018 写入 tools 实测回执 =====")
    log("date: 2026-12-17")
    log("case repo: lab-management-system-fastapi @ v0.1.6-20261210（冻结快照只读 import）")
    log("database: lab_ch18_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)")
    log(f"python: {sys.version.split()[0]}")
    for pkg in ("mcp", "sqlalchemy", "psycopg2-binary"):
        log(f"dep: {pkg}=={metadata.version(pkg)}")
    log(f"tools face: register_test_record(E116)/set_record_verdict(E120)，幂等键=record_id")

    ok_flags: list = []
    async with Client(params(SERVER_DB_URL)) as client:
        tools = await client.list_tools()
        names = [t.name for t in tools.tools]
        judge("TOOLS", "['register_test_record', 'set_record_verdict']", repr(sorted(names)), ok_flags)

        # ---- RUN-1 正常登记：白位样品 S-2026-0104-01 上新增一条检测记录 ----
        before = rows_count()
        r = await timed_call(client, "RUN-1", "register_test_record", REG_ARGS)
        after = rows_count()
        log(f"RUN-1> 库内行数对照: {before} -> {after}")
        sc = r.structured_content
        judge("RUN-1", "CREATED", sc["state"], ok_flags)
        judge("RUN-1", "2 -> 3", f"{before} -> {after}", ok_flags)
        log(f"RUN-1> 记录体: {json.dumps(sc['record'], ensure_ascii=False)}")

        # ---- RUN-2 重复登记对照：同参数重发，幂等温柔拒绝（不报错崩面）----
        before = rows_count()
        r = await timed_call(client, "RUN-2", "register_test_record", REG_ARGS)
        after = rows_count()
        log(f"RUN-2> 库内行数对照: {before} -> {after}")
        sc = r.structured_content
        judge("RUN-2", "IDEMPOTENT_REPLAY", sc["state"], ok_flags)
        judge("RUN-2", "TR-2026-1217-0001", sc["record"]["id"], ok_flags)
        judge("RUN-2", "3 -> 3", f"{before} -> {after}", ok_flags)
        log(f"RUN-2> note: {sc.get('note')}")

        # ---- RUN-3 正常流转：未判定种子行 TR-SEED-0002 设置 pass ----
        before = rows_count()
        r = await timed_call(client, "RUN-3", "set_record_verdict",
                             {"record_id": "TR-SEED-0002", "verdict": "pass"})
        after = rows_count()
        log(f"RUN-3> 库内行数对照: {before} -> {after}")
        sc = r.structured_content
        judge("RUN-3", "VERDICT_SET", sc["state"], ok_flags)
        judge("RUN-3", "pass", verdict_of("TR-SEED-0002"), ok_flags)
        judge("RUN-3", "None", str(sc["record"].get("previous_verdict")), ok_flags) if "previous_verdict" in sc else None

        # ---- RUN-4 同值幂等流转：已判定 pass 的种子行重设同值 ----
        r = await timed_call(client, "RUN-4", "set_record_verdict",
                             {"record_id": "TR-SEED-0001", "verdict": "pass"})
        sc = r.structured_content
        judge("RUN-4", "VERDICT_ALREADY_SET", sc["state"], ok_flags)
        judge("RUN-4", "pass", verdict_of("TR-SEED-0001"), ok_flags)
        log(f"RUN-4> note: {sc.get('note')}")

        # ---- RUN-5 异值流转拒绝：已判定 pass 改判 fail，温柔拒绝且不覆盖 ----
        r = await timed_call(client, "RUN-5", "set_record_verdict",
                             {"record_id": "TR-SEED-0001", "verdict": "fail"})
        p = payload_of(r)
        log(f"RUN-5> 负载: {json.dumps(p, ensure_ascii=False)}")
        judge("RUN-5", "VERDICT_CONFLICT", p["error_code"], ok_flags)
        judge("RUN-5", "False", str(p["retryable"]), ok_flags)
        judge("RUN-5", "pass", verdict_of("TR-SEED-0001"), ok_flags)

        # ---- RUN-6 故意失败回滚（P001 受控构造：字典外 parameter_code 触发 FK RESTRICT）----
        # 受控构造标注：本发是「故意失败请求」，PM-NOT-EXIST 为受控构造的非法值，
        # 仅用于验证「创建→校验→回滚」路径库内零残留，勿在生产环境复用该构造
        before = rows_count()
        r = await timed_call(client, "RUN-6", "register_test_record", {
            "record_id": "TR-2026-1217-DEAD",
            "sample_id": "S-2026-0104-01",
            "parameter_code": "PM-NOT-EXIST",
            "requirement": "受控构造的故意失败请求",
            "result": "不应落库",
        })
        after = rows_count()
        log(f"RUN-6> 库内行数对照: {before} -> {after}")
        p = payload_of(r)
        log(f"RUN-6> 负载: {json.dumps(p, ensure_ascii=False)}")
        judge("RUN-6", "CONSTRAINT_REJECTED", p["error_code"], ok_flags)
        judge("RUN-6", "3 -> 3", f"{before} -> {after}", ok_flags)
        judge("RUN-6", "False", str(record_exists("TR-2026-1217-DEAD")), ok_flags)

        # ---- RUN-7 非法参数：判定值不在家族码表（工具层值域前置校验）----
        r = await timed_call(client, "RUN-7", "set_record_verdict",
                             {"record_id": "TR-SEED-0002", "verdict": "excellent"})
        p = payload_of(r)
        log(f"RUN-7> 负载: {json.dumps(p, ensure_ascii=False)}")
        judge("RUN-7", "INVALID_ARGUMENT", p["error_code"], ok_flags)
        judge("RUN-7", "pass", verdict_of("TR-SEED-0002"), ok_flags)

        # ---- RUN-8 查无记录：不存在的主键判定（前置校验给定位线索）----
        r = await timed_call(client, "RUN-8", "set_record_verdict",
                             {"record_id": "TR-9999", "verdict": "pass"})
        p = payload_of(r)
        log(f"RUN-8> 负载: {json.dumps(p, ensure_ascii=False)}")
        judge("RUN-8", "VERDICT_RECORD_NOT_FOUND", p["error_code"], ok_flags)
        judge("RUN-8", "False", str(p["retryable"]), ok_flags)

    ok = not ok_flags
    log("PASS> 八发写域调用全部符合预期（登记 1 + 幂等对照 1 + 流转 3 + 回滚 1 + 拒绝 2）"
        if ok else "FAIL> 存在不符合预期的读数")
    with open(RECEIPT, "w", encoding="utf-8") as f:
        f.write("\n".join(RUN_LOG) + "\n")
    print("receipt ->", RECEIPT)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
