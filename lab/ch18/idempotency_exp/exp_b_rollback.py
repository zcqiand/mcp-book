# 用途：ch018 实验 B——故意失败回滚验证（P001 受控构造）：构造字典外 parameter_code
#       触发外键 RESTRICT 违约，验证「创建→校验→回滚」路径库内零残留
#       （行数前后不变 / 失败请求的主键在库内不存在 / 错误负载给出可恢复线索）
# 输入：无命令行参数；库连接与冻结仓 src 路径在下方常量；运行前置 = 先跑 exp_a_replay.py（回执 A 段在前）
# Output：stdout 全文（调用方重定向进回执）+ 追加 _work/receipts/ch18-idempotency-exp.txt（B 段）；
#         确定性（同输入同输出）
# 复用提示：仅本章一次性；P001 受控构造标注——本实验的失败值（PM-NOT-EXIST）是故意
#          构造的非法数据，只用于验证事务回滚，勿在生产环境复用该构造；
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

# 实验专用主键（只查自家键，不碰种子行与正式记录）
EXP_KEY = "TR-EXP-B-CONTROLLED-FAIL"
CLEAN_ENGINE = create_engine(DB_URL)


def self_clean() -> int:
    """清掉上次运行可能的残留（正常情况下应为 0 行——这正是本实验要验证的）。"""
    with CLEAN_ENGINE.begin() as conn:
        return conn.execute(
            text("DELETE FROM test_records WHERE id = :rid"), {"rid": EXP_KEY}
        ).rowcount


def rows_count() -> int:
    with CLEAN_ENGINE.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM test_records")).scalar_one()


def record_exists(record_id: str) -> bool:
    with CLEAN_ENGINE.connect() as conn:
        return conn.execute(
            text("SELECT 1 FROM test_records WHERE id = :rid"), {"rid": record_id}
        ).first() is not None


def server_env(database_url: str) -> dict:
    return {**os.environ, "DATABASE_URL": database_url, "PYTHONPATH": FROZEN_SRC}


def params(database_url: str) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=[os.path.abspath(SERVER)],
        env=server_env(database_url),
        cwd=os.path.abspath(os.path.join(HERE, "..", "..", "..")),
    )


def error_payload_of(result) -> dict:
    return json.loads(result.content[0].text.split(": ", 1)[1])


RUN_LOG: list[str] = []


def log(line: str) -> None:
    print(line)
    RUN_LOG.append(line)


def judge(expected: str, actual: str) -> bool:
    passed = expected == actual
    log(f"   预期 {expected}  实际 {actual}  {'PASS' if passed else 'FAIL'}")
    return passed


# P001 受控构造标注：以下失败值是「故意失败请求」的构造件，不是脏数据录入练习。
# 受控点在 parameter_code：字典外代码（PM-NOT-EXIST）不在 inspection_parameters，
# 实码对 parameter_code 无业务前置校验（FK 撞库语义），违约由 testrec_param_fk
# 在 flush 时拦下 → 事务回滚 → 零残留
FAIL_ARGS = {
    "record_id": EXP_KEY,
    "sample_id": "S-2026-0104-01",
    "parameter_code": "PM-NOT-EXIST",
    "standard_code": None,
    "requirement": "受控构造的故意失败请求（实验 B）",
    "result": "不应落库",
}


async def main() -> int:
    log("")
    log("===== ch018 实验 B：故意失败回滚验证（P001 受控构造） =====")
    log("date: 2026-12-17")
    log("case repo: lab-management-system-fastapi @ v0.1.6-20261210（冻结快照只读 import）")
    log("database: lab_ch18_verify @ 127.0.0.1:54321 (embedded-postgres, postgres/postgres)")
    log(f"dep: mcp=={metadata.version('mcp')}")
    log("受控构造标注: parameter_code=PM-NOT-EXIST 为字典外非法值，仅验证回滚路径，勿复用于生产")
    cleaned = self_clean()
    log(f"self-clean> 上次残留实验行清除: {cleaned} 行（正常应为 0——回滚不该留残骸）")

    ok = True
    async with Client(params(SERVER_DB_URL)) as client:
        log(f"故意失败请求体: {json.dumps(FAIL_ARGS, ensure_ascii=False)}")

        before = rows_count()
        log(f"行前> test_records 行数 = {before}")
        t0 = time.perf_counter()
        r1 = await client.call_tool("register_test_record", FAIL_ARGS)
        ms1 = (time.perf_counter() - t0) * 1000
        p1 = error_payload_of(r1)
        log(f"B1 故意失败发> 耗时 {ms1:.1f} ms  is_error={getattr(r1, 'is_error', '?')}  "
            f"负载: {json.dumps(p1, ensure_ascii=False)}")
        after = rows_count()
        log(f"行后> test_records 行数 = {after}")

        # 断言一：违约被约束拦下并映射为业务拒绝态（不是裸 500 崩面）
        ok &= judge("True", str(getattr(r1, "is_error", False)))
        ok &= judge("CONSTRAINT_REJECTED", str(p1.get("error_code")))
        ok &= judge("False", str(p1.get("retryable")))
        # 断言二：零残留——行数不变，失败请求的主键在库内不存在
        ok &= judge(f"{before} -> {before}", f"{before} -> {after}")
        ok &= judge("False", str(record_exists(EXP_KEY)))
        # 断言三：负载带可恢复线索（hint 指向字典核对，而不是让模型盲试）
        ok &= judge("True", str(bool(p1.get("hint"))))

    log("PASS> 实验 B 三组断言全过：约束拒绝映射 + 回滚零残留 + 可恢复线索"
        if ok else "FAIL> 实验 B 存在不符合预期的读数")
    with open(RECEIPT, "a", encoding="utf-8") as f:
        f.write("\n".join(RUN_LOG) + "\n")
    print("receipt (B 段已追加) ->", RECEIPT)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
