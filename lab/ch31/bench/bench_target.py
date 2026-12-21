"""ch31 压测目标启动器：原样拉起 lab/ch28 工具层最新完整形态（只读复用）。

压测对象选择理由（回执同文）：
    随书仓工具层的服务承载形态至 ch28 达到最新完整态——
    MCPServer（mcp==2.3.0）+ Streamable HTTP（streamable_http_app）
    + 租户注入中间件（纯 ASGI：验签 → set_context → 放行 → finally 复位）
    + Starlette Mount 装配 + /health 匿名探针，ops 工具面三件
    （get_check_catalog / run_health_check / inject_fault）。
    ch29 只是部署形态变化（容器化，本机无 Docker 不在压测口径），
    ch30 是双仓静态走查（零 server），工具层实码本体未再演进——
    故 ch28 形态即「工具层最新完整形态」。
    本文件零拷贝零改动：把 lab/ch28 目录加入 sys.path 后 import 模块，
    直接调用其 run_serve(port)——压测打到的是盘上那份 ch28 实码，
    不存在「压测副本与正文物不一致」的空间。ch28 文件只读不改。

运行（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch31/bench/bench_target.py --serve --port 8310

端口：8310（备用 8311；避开在册段 8250-8291 与 ch09 的 8210）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CH28_DIR = Path(__file__).resolve().parents[2] / "ch28"


def main() -> int:
    parser = argparse.ArgumentParser(description="ch31 压测目标：ch28 工具层最新完整形态")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻运行")
    parser.add_argument("--port", type=int, default=8310)
    args = parser.parse_args()
    if not args.serve:
        print("FAIL> 本启动器只支持 --serve 形态（编排由 bench_run.py 承担）")
        return 1
    sys.path.insert(0, str(CH28_DIR))
    # 只读复用：import 即 ch28 盘上实码本体，本工程不复制不修改
    import tools_ops_health as ops  # noqa: E402  (路径在上面动态注入)

    print(f"bench-target> 压测对象=lab/ch28/tools_ops_health.py serve 形态（import 原样装配，port={args.port}）")
    ops.run_serve(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
