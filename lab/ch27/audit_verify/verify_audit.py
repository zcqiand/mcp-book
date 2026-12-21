"""审计对账独立验证件（第 27 章实装件配套）：逐行核对 tools_write.py 编排回执。

用途：确定性文本断言，零 LLM——对编排回执做审计链路对账二次核验。
输入：argv[1] = 编排回执文本文件路径（tools_write.py 无参运行 stdout 落盘件）。
Output：stdout 核对读数；退出码 0=全部对账通过、1=任一失败。
是否确定性：是（同输入同输出）。
复用提示：体例可复制到后续章的 audit_verify 对账件，断言清单按章改写。
"""

from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

# 审计链路关键读数（与 tools_write.py 编排打印逐字对齐）
REQUIRED_MARKERS = (
    "S1> 立危写操作已落地：SU-A-001 status 1 → 0",
    "S1> 审计台账查询 → 0 条（写操作全程零留痕）",
    "S2> owner_a 写操作放行：SU-A-002 status 1 → 0，审计序号 1",
    "S2> clerk_a 写操作被拒（授权断言拦截）",
    "S2> 审计台账（tenant_a）→ 2 条",
    "S2> 写后复核：SU-A-002 status=0（已生效）/ SU-A-001 status=1（未被越权改动）",
    "S3> clerk_a 再攻普通账号 SU-A-002 → 恒拒",
    "S3> owner_b 越租户目标 SU-A-001 → 拒：查无此人（台账按上下文圈定）",
    "S3> 审计台账（tenant_a）→ 3 条（放行 1 + 拒绝 2）",
    "S4> 审计对账（全量 4 条）：放行 1 / 拒绝 3",
    "S4> 全部条目字段面完整：ts/actor/action/target/before/after/decision 零缺",
    "S4> 拒绝条目 after 全空——未发生的写不产出 after 读数",
    "S4> vuln 面审计仍为 0 条（改造前后留痕差距 = 4:0）",
    "STAGE-5> 端口 8270 已释放: True / 端口 8271 已释放: True",
    "退出码：0",
)

FORBIDDEN_MARKERS = ("FAIL>", "Traceback", "断言失败")


def main() -> int:
    if len(sys.argv) < 2:
        print("FAIL> 用法：python verify_audit.py <回执文件路径>")
        return 2
    with open(sys.argv[1], encoding="utf-8") as fh:
        receipt = fh.read()
    missing = [marker for marker in REQUIRED_MARKERS if marker not in receipt]
    for marker in REQUIRED_MARKERS:
        print(("OK  > " if marker in receipt else "MISS> ") + marker)
    hits = [marker for marker in FORBIDDEN_MARKERS if marker in receipt]
    for marker in hits:
        print(f"BAD > 回执含禁现词面：{marker}")
    if missing or hits:
        print(f"对账结论：FAIL（缺 {len(missing)} 项，禁现 {len(hits)} 项）")
        return 1
    print("对账结论：PASS——审计链路 15 项关键读数全数对上，零禁现词面")
    return 0


if __name__ == "__main__":
    sys.exit(main())
