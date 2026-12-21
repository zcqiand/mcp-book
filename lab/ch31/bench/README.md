# lab/ch31/bench —— 工具层压测工程（第 31 章《性能与并发》实测件）

## 压测对象

`lab/ch28/tools_ops_health.py` 的 serve 形态（工具层最新完整形态），
经 `bench_target.py` import 原样装配，零拷贝零改动（ch28 文件只读）。

## 文件

- `bench_target.py` —— 压测目标启动器（--serve --port 8310）
- `bench_run.py` —— 编排形态：拉起 server → 协议自举 → 并发档扫（c=1/4/8/16）
  → 传输层/工具函数分解对照 → 受控退出 → 端口释放验证 → 回执落盘
- `.gitignore` —— 排除 `_work/`（运行产物）与 `__pycache__/`

## 运行方式（在 mcp-book 仓根）

```
.venv/Scripts/python.exe lab/ch31/bench/bench_run.py
```

- 端口 8310（被占自动改用 8311；避开在册段 8250-8291）
- 回执：`output/xr-know-027/_work/receipts/ch31-bench-receipt.txt`
- 原始读数：本目录 `_work/results-*.json`（不入库）

## 冻结口径

mcp==2.3.0 / spec revision 2026-07-28 / 传输 streamable-http /
venv：python 3.10.11（mcp-book 仓根 .venv，零新增依赖）。
本机 httpx 以 httpx2==2.14.0 名义在册（ch28 先例：`import httpx2 as httpx`）。
