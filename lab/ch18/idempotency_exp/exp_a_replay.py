# 用途：ch018 实验 A——幂等重放对照：同一登记请求连发 2 次，第 2 次被幂等温柔拒绝
#       （输出对照：两发请求逐字相同 / 第 1 发 CREATED 第 2 发 IDEMPOTENT_REPLAY /
#       既有记录标识一致 / 库内行数前后不变）
# 输入：无命令行参数；库连接与冻结仓 src 路径在下方常量；运行前置 = 先跑 ../_work/seed_db.py
# Output：stdout 全文（调用方重定向进回执）+ 覆写 _work/receipts/ch18-idempotency-exp.txt
#         （A 段；实验 B 以追加模式续写同文件）；确定性（同输入同输出）
# 复用提示：仅本章一次性；脚本启动先清自家幂等键（TR-EXP-A-0001）保证可重跑；
#          禁碰 lab_ch15/17_verify 与其他章的数据行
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
RECEIPT = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\_work\receipts\ch18-idempotency-exp.txt"

DB_URL = "postgresql+psycopg2://postgres:postgres@127.0.0.1:54321/lab_ch18_verify"
SERVER_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch18_verify"
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"

# 实验专用幂等键（只清自家键，不碰种子行与回执产出的正式记录）
EXP_KEY = "TR-EXP-A-0001"
CLEAN_ENGINE = create_engine(DB_URL)


def self_clean() -> int:
    """清掉上次运行残留的实验行：重跑第一发必须仍是 CREATED（确定性前提）。"""
    with CLEAN_ENGINE.begin() as conn:
        deleted = conn.execute(
            text("DELETE FROM test_records WHERE id = :rid"), {"rid": EXP_KEY}
        ).rowcount
    return deleted


def rows_count() -> int:
    with CLEAN_ENGINE.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM test_records")).scalar_one()


def server_env(database_url: str) -> dict:
    return {**os.environ, "DATABASE_URL": database_url, "PYTHONPATH": FROZEN_SRC}


def params(database_url: str) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=[os.path.abspath(SERVER)],
        env=server_env(database_url),
        cwd=os.path.abspath(os.path.join(HERE, "..", "..", "..")),
    )


def payload_of(result) -> dict:
    if result.is_error:
        return {"__error__": json.loads(result.content[0].text.split(": ", 1)[1])}
    return json.loads(json.dumps(result.structured_content))


RUN_LOG: list[str] = []


def log(line: str) -> None:
    print(line)
    RUN_LOG.append(line)


def judge(expected: str, actual: str) -> bool:
    passed = expected == actual
    log(f"   预期 {expected}  实际 {actual}  {'PASS' if passed else 'FAIL'}")
    return passed


# 实验请求体：A1 与 A2 逐字同一份（连点两次提交按钮的受控复刻）
EXP_ARGS = {
    "record_id": EXP_KEY,
    "sample_id": "S-2026-0103-01",
    "parameter_code": "PM-CONCRETE-COMPRESS",
    "standard_code": "ST-GB50081",
    "requirement": "60t HRB400E 拉伸复检（实验 A 对照构造）",
    "result": "461 MPa / 615 MPa",
}


async def main() -> int:
    log("===== ch018 实验 A：幂等重放对照（同一登记请求连发 2 次） =====")
    log("date: 2026-12-17")
    log("case repo: lab-management-system-fastapi @ v0.1.6-20261210（冻结快照只读 import）")
    log("database: lab_ch18_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)")
    log(f"dep: mcp=={metadata.version('mcp')}")
    cleaned = self_clean()
    log(f"self-clean> 上次残留实验行清除: {cleaned} 行（0 = 首跑 / 1 = 重跑清理）")

    ok = True
    async with Client(params(SERVER_DB_URL)) as client:
        log(f"请求体 A1 = 请求体 A2（逐字相同）: {json.dumps(EXP_ARGS, ensure_ascii=False)}")

        before = rows_count()
        log(f"行前> test_records 行数 = {before}")
        t0 = time.perf_counter()
        r1 = await client.call_tool("register_test_record", EXP_ARGS)
        ms1 = (time.perf_counter() - t0) * 1000
        p1 = payload_of(r1)
        log(f"A1 第 1 发> 耗时 {ms1:.1f} ms  响应 state={p1.get('state')} id={p1.get('record', {}).get('id')}")
        mid = rows_count()
        log(f"行中> test_records 行数 = {mid}")
        ok &= judge("CREATED", str(p1.get("state")))
        ok &= judge(f"{before} -> {before + 1}", f"{before} -> {mid}")

        t0 = time.perf_counter()
        r2 = await client.call_tool("register_test_record", EXP_ARGS)
        ms2 = (time.perf_counter() - t0) * 1000
        p2 = payload_of(r2)
        log(f"A2 第 2 发> 耗时 {ms2:.1f} ms  响应 state={p2.get('state')} id={p2.get('record', {}).get('id')}")
        after = rows_count()
        log(f"行后> test_records 行数 = {after}")
        log(f"A2 note> {p2.get('note')}")

        # 断言一：第 2 发不是错误、不是新行，而是幂等温柔拒绝
        ok &= judge("True", str(not getattr(r2, "is_error", True)))
        ok &= judge("IDEMPOTENT_REPLAY", str(p2.get("state")))
        # 断言二：两发返回同一记录标识（第 2 发拿到的是第 1 发的既有记录）
        ok &= judge(str(p1.get("record", {}).get("id")), str(p2.get("record", {}).get("id")))
        ok &= judge(str(p1.get("record", {}).get("created_at")), str(p2.get("record", {}).get("created_at")))
        # 断言三：库内行数不变——重放零写入
        ok &= judge(f"{before + 1} -> {before + 1}", f"{mid} -> {after}")

    log("PASS> 实验 A 三组断言全过：重放温柔拒绝 + 记录标识一致 + 行数不变"
        if ok else "FAIL> 实验 A 存在不符合预期的读数")
    with open(RECEIPT, "w", encoding="utf-8") as f:
        f.write("\n".join(RUN_LOG) + "\n")
    print("receipt (A 段，B 段由 exp_b_rollback.py 追加) ->", RECEIPT)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
