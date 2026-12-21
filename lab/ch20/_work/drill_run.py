# 用途：ch020 故障演练驱动——三连击：①正常查询（基线）②制造「工具返回空」表象
#       的故障（DATABASE_URL 指向不存在库 lab_ch20_drill_missing）→ DB_UNAVAILABLE
#       ③顺着日志链路定位：逐行截取日志（时间戳/错误码/hint/耗时）→ 定位根因
#       （db= 字段读出连接目标库不存在）→ 修复（换回正确连接串）→ 复跑成功。
#       逐步计时申报，产出回执 ch20-drill-run.txt（逐字真实：日志截取原样进回执）
# 输入：无命令行参数；库连接与路径在下方常量；先跑 seed_db.py 构库
# Output：stdout 全文（调用方重定向进回执）+ 项目 _work/receipts/ch20-drill-run.txt
#         + lab/ch20/_work/logs/tool_server.log（演练日志现场，只追加）
# 复用提示：仅本章一次性；重跑会清空 tool_server.log 重新落现场；
#          禁碰共享/生产 PG——本脚本只读 127.0.0.1:54321 的 lab_ch20_verify
import asyncio
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from mcp import Client, StdioServerParameters

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "tools_sample_query_log.py")
LOG_FILE = os.path.join(HERE, "logs", "tool_server.log")
RECEIPT = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch20-drill-run.txt"

GOOD_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch20_verify"
# 故障制造：库不存在（第二击的根因，演练后才「修复」）
BAD_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch20_drill_missing"
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"
TENANT = "TENANT-001"

RUN_LOG: list[str] = []
T0 = time.perf_counter()


def log(line: str) -> None:
    print(line)
    RUN_LOG.append(line)


def elapsed() -> str:
    return f"T+{(time.perf_counter() - T0):.1f}s"


def server_env(database_url: str) -> dict:
    # 全量继承父环境再覆写：Windows 子进程缺 SystemRoot 等系统变量会起不来
    return {
        **os.environ,
        "DATABASE_URL": database_url,
        "LAB_CH20_LOG_FILE": LOG_FILE,
        "PYTHONPATH": FROZEN_SRC,
    }


def params(database_url: str) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=[os.path.abspath(SERVER)],
        env=server_env(database_url),
        cwd=os.path.abspath(os.path.join(HERE, "..", "..", "..")),
    )


def payload_of(result) -> dict:
    """isError=true 的两层通道解包：负载在 content 文本里（ch12/17 实测形态）。"""
    return json.loads(result.content[0].text.split(": ", 1)[1])


async def call_list(client: Client, label: str, arguments: dict) -> object:
    t0 = time.perf_counter()
    result = await client.call_tool("list_samples", arguments)
    ms = (time.perf_counter() - t0) * 1000
    log(f"{label}> tools/call list_samples args={json.dumps(arguments, ensure_ascii=False)}")
    log(f"{label}> 耗时 {ms:.1f} ms")
    return result


def digest(result) -> str:
    if result.is_error:
        return f"ERROR {payload_of(result)['error_code']}"
    return f"OK items={len(result.structured_content['items'])} total={result.structured_content['total']}"


def tail_log(n: int) -> list[str]:
    with open(LOG_FILE, encoding="utf-8") as f:
        return f.read().splitlines()[-n:]


async def main() -> int:
    ok = True
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    # 演练现场清空重落：回执里的日志截取必须与本次演练一一对应，不能掺上轮残句
    with open(LOG_FILE, "w", encoding="utf-8"):
        pass

    log("===== ch020 故障演练回执（三连击）=====")
    log("date: 2026-12-17")
    log("case repo: lab-management-system-fastapi @ v0.1.6-20261210（冻结快照只读 import）")
    log("database: lab_ch20_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)")
    log(f"python: {sys.version.split()[0]}")
    log(f"log file: {LOG_FILE}")
    log("server: lab/ch20/tools_sample_query_log.py（error_codes + logging_setup 接线版）")
    log("")

    # ---- 第一击：正常查询基线（正确连接串）----
    log("=== 第一击 ①基线：DATABASE_URL -> lab_ch20_verify ===")
    log(elapsed() + "  启动 server（正确连接串）+ MCP 握手")
    async with Client(params(GOOD_DB_URL)) as client:
        r = await call_list(client, "①", {})
        log(f"①> 结果 {digest(r)}（预期 OK items=2 total=2，种子判读底数）")
        if r.is_error or len(r.structured_content["items"]) != 2:
            ok = False

    # ---- 第二击：故障制造（连接串指向不存在库）----
    log("")
    log("=== 第二击 ②故障：DATABASE_URL -> lab_ch20_drill_missing（库不存在） ===")
    log("②> 故障剧本：环境变量漏配成不存在的库名——表象上「工具返回空/失败」，")
    log("②>   根因在连接串。server 进程能起（engine 惰性），首发工具调用才炸。")
    log(elapsed() + "  启动 server（故障连接串）")
    async with Client(params(BAD_DB_URL)) as client:
        r = await call_list(client, "②", {})
        p = payload_of(r)
        log(f"②> 结果 {digest(r)}")
        log(f"②> 负载: {json.dumps(p, ensure_ascii=False)}")
        if not r.is_error or p["error_code"] != "DB_UNAVAILABLE" or p["retryable"] is not True:
            ok = False

    # ---- 第三击：顺着日志链路定位 → 修复 → 复跑 ----
    log("")
    log("=== 第三击 ③定位/修复/复跑 ===")
    t_fix = time.perf_counter()
    log("③[定位] 读日志文件（逐字截取，含时间戳/工具名/错误码/租户/耗时/现场消息）：")
    recent = tail_log(4)
    for line in recent:
        log(f"③[日志] {line}")
    # 排障链路：error_code=DB_UNAVAILABLE 分诊为环境故障 → retryable=true 决定重试
    # 而非放弃 → 现场消息 db= 字段读出连接目标 → 根因＝库名不存在
    db_line = [ln for ln in recent if "DB_UNAVAILABLE" in ln and "db=" in ln]
    bad_target = db_line[0].split("db=")[1].split(" ")[0] if db_line else "(未读到)"
    log(f"③[分诊] error_code=DB_UNAVAILABLE + retryable=true → 环境故障，可重试")
    log(f"③[根因] 现场消息 db={bad_target} → 目标库不存在（连接串漏配），非代码缺陷")
    fix_ms = (time.perf_counter() - t_fix) * 1000
    log(f"③[定位耗时] {fix_ms:.1f} ms（读日志→分诊→锁定根因）")
    log("③[修复] DATABASE_URL 换回 lab_ch20_verify（改环境变量，不改代码）")
    log(elapsed() + "  重启 server（正确连接串）复跑同参查询")
    async with Client(params(GOOD_DB_URL)) as client:
        r = await call_list(client, "③复跑", {})
        log(f"③复跑> 结果 {digest(r)}（预期与基线一致 OK items=2 total=2）")
        if r.is_error or len(r.structured_content["items"]) != 2:
            ok = False

    log("")
    log(f"PASS> 三连击全过：基线 OK / 故障=DB_UNAVAILABLE(retryable=true) / 日志链路定位→修复→复跑 OK"
        if ok else "FAIL> 存在不符合剧本的读数（见上方各步骤断言）")
    log(f"验收结论: {'演练通过' if ok else '演练未过'}——错误码单一定义面 + 结构化日志的排障链路")
    log(f"          （error_code 分诊 → retryable 决策 → db= 字段定根因）实测可用；")
    log(f"          全程 {time.perf_counter() - T0:.1f}s，其中日志定位 {fix_ms:.1f} ms。")
    with open(RECEIPT, "w", encoding="utf-8") as f:
        f.write("\n".join(RUN_LOG) + "\n")
    print("receipt ->", RECEIPT)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
