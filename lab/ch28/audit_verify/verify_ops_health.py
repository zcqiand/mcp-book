"""运维自检 tools 实验回执独立校验（第 28 章实装件配套校验件）。

用途：对 ch28 编排回执做 REQUIRED/FORBIDDEN 词面机检——正常态全绿巡检、
分级驱动（warn/fail 各一读）、复原复检、角色面拒绝、健康探针与受控退出
六组读数必须同框；FORBIDDEN 词面（FAIL>、Traceback、断言失败）必须零命中。
输入：回执路径（默认 ch28-ops-health-run.txt）。
输出：逐组 PASS/FAIL 行 + 汇总（全过 exit 0，否则 exit 1）。
确定性：同输入同输出（纯词面断言，无网络无随机）。
复用提示：沿 ch27 verify_audit.py 词面断言骨架；改章节时换 MARKERS 两表。
"""

from __future__ import annotations

import sys
from pathlib import Path

REQUIRED_MARKERS = [
    ("S0", "环境头", "mcp==2.3.0"),
    ("S0", "环境头", "spec revision 2026-07-28"),
    ("S0", "环境头", "127.0.0.1"),
    ("S0", "域锚", "v0.1.9-20261102"),
    ("S0", "域锚", "匿名 200 纯探针"),
    ("H0", "协议自举", "tools/list → 200"),
    ("H0", "健康探针", "/health 匿名探针 → 200 无 body"),
    ("H1", "正常态巡检", "overall=ok"),
    ("H1", "全量汇总", "ok 7 / warn 0 / fail 0"),
    ("H1", "角色面拒绝", "role-not-authorized"),
    ("H2", "warn 面", "overall=warn"),
    ("H2", "fail 面", "overall=fail"),
    ("H2", "安全破读数", "白名单"),
    ("H3", "复原复检", "overall=ok"),
    ("H3", "可复原", "分级可复原"),
    ("S4", "端口释放", "端口 8280 已释放: True"),
    ("S4", "总通过", "正常态巡检 / 故障态对照 / 复原复检 / 受控退出 全部通过"),
    ("S4", "退出码行", "退出码：0"),
]

FORBIDDEN_MARKERS = ["FAIL>", "Traceback", "断言失败", "SU-A-001", "role-not-authorized FAIL"]


def main() -> int:
    receipt = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[5] / "_work" / "receipts" / "ch28-ops-health-run.txt"
    text = receipt.read_text(encoding="utf-8")
    passed = 0
    for stage, group, marker in REQUIRED_MARKERS:
        ok = marker in text
        print(f"[{'PASS' if ok else 'FAIL'}] {stage} {group}: {marker}")
        passed += ok
    bad = [m for m in FORBIDDEN_MARKERS if m in text]
    ok = not bad
    print(f"[{'PASS' if ok else 'FAIL'}] FORBIDDEN 零命中: {bad if bad else '无'}")
    passed += ok
    total = len(REQUIRED_MARKERS) + 1
    print(f"校验汇总: {passed}/{total} 过")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
