# 用途：ch017 最小 MCP 客户端实测——stdio 拉起 lab/ch17/tools_sample_query.py，
#       tools/list + 逐工具 tools/call（含查无记录 / 非法参数 / 连接失败三条错误路径），
#       逐发计时（perf_counter，毫秒），产出回执 ch17-query-run.txt
# 输入：无命令行参数；库连接与冻结仓 src 路径在下方常量
# Output：stdout 全文（调用方重定向进回执）+ _work/receipts/ch17-query-run.txt；确定性（同输入同输出）
# 复用提示：仅本章一次性；重跑前先跑 seed_db.py 重建种子
import asyncio
import json
import os
import sys
import time
from importlib import metadata

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from mcp import Client, StdioServerParameters

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "tools_sample_query.py")
RECEIPT = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch17-query-run.txt"

# 验证库：只碰本机 127.0.0.1:54321 的 lab_ch17_verify（铁律：共享/生产 PG 零接触）
DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch17_verify"
BAD_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch17_nonexistent"
# server 进程要 import 冻结仓实码（只读）：PYTHONPATH 指向 tag 快照 src
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"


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
    """把一发 tools/call 的结果压成一行摘要（行数或错误码）。"""
    if result.is_error:
        text = result.content[0].text
        # 结构化负载在 message 文本里（ch12 实测形态），还原 error_code
        try:
            payload = json.loads(text.split(": ", 1)[1])
            return f"ERROR {payload.get('error_code')} retryable={payload.get('retryable')}"
        except (IndexError, json.JSONDecodeError):
            return f"ERROR raw[:80]={text[:80]!r}"
    sc = result.structured_content
    if isinstance(sc, dict) and "items" in sc:
        return f"OK items={len(sc['items'])} total={sc['total']}"
    if isinstance(sc, dict):
        return f"OK keys={len(sc)}"
    return "OK"


def payload_of(result) -> dict:
    return json.loads(result.content[0].text.split(": ", 1)[1])


RUN_LOG: list[str] = []


def log(line: str) -> None:
    print(line)
    RUN_LOG.append(line)


async def timed_call(client: Client, label: str, name: str, arguments: dict) -> None:
    """发一发 tools/call 并记录：工具名/参数/耗时/返回行数或错误态。"""
    t0 = time.perf_counter()
    result = await client.call_tool(name, arguments)
    ms = (time.perf_counter() - t0) * 1000
    log(f"{label}> tools/call {name} args={json.dumps(arguments, ensure_ascii=False)}")
    log(f"{label}> 耗时 {ms:.1f} ms  结果 {result_digest(result)}")
    return result


async def main() -> int:
    log("===== ch017 查询 tools 实测回执 =====")
    log("date: 2026-12-17")
    log("case repo: lab-management-system-fastapi @ v0.1.6-20261210（冻结快照只读 import）")
    log(f"database: lab_ch17_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)")
    log(f"python: {sys.version.split()[0]}")
    for pkg in ("mcp", "mcp-types", "sqlalchemy", "psycopg2-binary"):
        log(f"dep: {pkg}=={metadata.version(pkg)}")

    ok = True
    # ---- server 1：真库 lab_ch17_verify ----
    log("=== server 1: DATABASE_URL -> lab_ch17_verify ===")
    async with Client(params(DB_URL)) as client:
        tools = await client.list_tools()
        names = [t.name for t in tools.tools]
        log(f"TOOLS> 工具面: {', '.join(names)}（预期 2 条：list_samples/get_sample，E103/E105/E106 写面不进）")
        if names != ["list_samples", "get_sample"]:
            ok = False

        # 1 无参全量列表
        r = await timed_call(client, "CALL-1", "list_samples", {})
        if r.is_error or len(r.structured_content["items"]) != 8:
            ok = False

        # 2 关键字过滤（钢筋 -> 拉伸单两张钢筋试件）
        r = await timed_call(client, "CALL-2", "list_samples", {"keyword": "钢筋"})
        if r.is_error or len(r.structured_content["items"]) != 2:
            ok = False

        # 3 分页切片：page_size=3 page=2 -> 第 4-6 条
        r = await timed_call(client, "CALL-3", "list_samples", {"page": 2, "page_size": 3})
        if r.is_error or len(r.structured_content["items"]) != 3 or r.structured_content["total"] != 8:
            ok = False

        # 4 receipt_id 过滤（HR-2026-0103 -> 两件钢筋试件）
        r = await timed_call(client, "CALL-4", "list_samples", {"receipt_id": "HR-2026-0103"})
        if r.is_error or len(r.structured_content["items"]) != 2:
            ok = False

        # 5 详情：首条样品 + 委托单面（复用实码 relationship）
        first_id = "S-2026-0104-01"  # created_at 最新（DESC 首条）
        r = await timed_call(client, "CALL-5", "get_sample", {"sample_id": first_id})
        if r.is_error or r.structured_content["sample_code"] != "YP-2026-0104-01":
            ok = False
        log(f"CALL-5> 详情摘要: {json.dumps(r.structured_content.get('receipt'), ensure_ascii=False)}")

        # 6 错误路径一：查无记录（不存在的主键 -> SAMPLE_NOT_FOUND）
        r = await timed_call(client, "CALL-6", "get_sample", {"sample_id": "S-9999-9999"})
        p = payload_of(r)
        log(f"CALL-6> 负载: {json.dumps(p, ensure_ascii=False)}")
        if not r.is_error or p["error_code"] != "SAMPLE_NOT_FOUND" or p["retryable"] is not False:
            ok = False

        # 7 错误路径二：非法参数（page=0 -> INVALID_ARGUMENT）
        r = await timed_call(client, "CALL-7", "list_samples", {"page": 0})
        p = payload_of(r)
        log(f"CALL-7> 负载: {json.dumps(p, ensure_ascii=False)}")
        if not r.is_error or p["error_code"] != "INVALID_ARGUMENT":
            ok = False

    # ---- server 2：连不上的库（连接失败路径）----
    log("=== server 2: DATABASE_URL -> lab_ch17_nonexistent（库不存在） ===")
    async with Client(params(BAD_DB_URL)) as client:
        r = await timed_call(client, "CALL-8", "list_samples", {})
        p = payload_of(r)
        log(f"CALL-8> 负载: {json.dumps(p, ensure_ascii=False)}")
        if not r.is_error or p["error_code"] != "DB_UNAVAILABLE" or p["retryable"] is not True:
            ok = False

    log("PASS> 三条错误路径 + 五发正常读全部符合预期" if ok else "FAIL> 存在不符合预期的读数")
    with open(RECEIPT, "w", encoding="utf-8") as f:
        f.write("\n".join(RUN_LOG) + "\n")
    print("receipt ->", RECEIPT)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
