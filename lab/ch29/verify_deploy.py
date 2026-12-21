"""第 29 章部署回执对账件（非书稿代码清单）：词面机检 ch29-deploy-run.txt。

对账逻辑沿 lab/ch27/audit_verify/verify_audit.py 与 lab/ch28/audit_verify/
verify_ops_health.py 惯例：REQUIRED_MARKERS 逐项计数（应现词面），
FORBIDDEN_MARKERS 零命中（禁现词面），全部通过退出码 0，任一失败退出码 1。

运行方式（在 mcp-book 仓根，回执缺省取 xr-know-027/_work/receipts/）：
    .venv/Scripts/python.exe lab/ch29/verify_deploy.py [回执文件路径]
"""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

LAB_DIR = Path(__file__).resolve().parent            # lab/ch29
BASE = LAB_DIR.parents[3]                            # output/xr-know-027
DEFAULT_RECEIPT = BASE / "_work" / "receipts" / "ch29-deploy-run.txt"

REQUIRED_MARKERS: list[str] = [
    "STAGE-0",
    "STAGE-1",
    "STAGE-2",
    "STAGE-3",
    "STAGE-4",
    "容器路线申报",                    # 申报块（无容器运行时如实申报）
    "mcp==2.3.0",                     # 冻结口径（环境点验与 Dockerfile 声明两处）
    "2026-07-28",                     # spec revision
    "PARSED> Dockerfile 依赖声明",     # STAGE-1 声明集解析
    "VENV> 等价 venv 基座 python 3.11",  # 等价 venv 基座与镜像基底同主版本
    "声明集对拍 freeze",               # STAGE-1 freeze 对拍
    "host=0.0.0.0 port=8290",         # 容器形态参数
    "0.0.0.0 绑定面连通（局域网 IP）",  # 容器外可达前提证据
    "SDK tools/list",                 # 探针第一发
    "SDK tools/call list_labs",       # 探针第二发
    "SDK tools/call get_test_records",  # 探针第三发
    "SDK 故意失败一发（未知实验室名）",  # 探针第四发（工具层错误走 isError）
    "env 三件套 key 集一致",           # STAGE-3 配置复现核心断言
    "端口依赖：8290 与在册占用零冲突",  # STAGE-3 端口面
    "端口已释放",                     # STAGE-4
    "CONCLUSION> ch29-deploy PASS",   # 结论行（exit 0 同义）
]

FORBIDDEN_MARKERS: list[str] = [
    "FAIL>",
    "Traceback",
    "断言失败",
]


def main() -> int:
    receipt_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RECEIPT
    if not receipt_path.exists():
        print(f"断言失败> 回执不存在：{receipt_path}")
        return 1
    text = receipt_path.read_text(encoding="utf-8")
    total, passed = 0, 0
    for marker in REQUIRED_MARKERS:
        n = text.count(marker)
        total += 1
        status = "ok" if n >= 1 else "MISSING"
        passed += n >= 1
        print(f"REQ[{status}] x{n}: {marker}")
    for marker in FORBIDDEN_MARKERS:
        n = text.count(marker)
        total += 1
        status = "ok" if n == 0 else "HIT"
        passed += n == 0
        print(f"FORBID[{status}] x{n}: {marker}")
    print(f"SUMMARY> {passed}/{total} 通过（回执：{receipt_path}）")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
