# lab/ch32 — 多 server 组合示例（第 32 章实装件）

本章 deliverable「双项目 server 组合运行回执（同一客户端双连接）」的实测工程。
两个被组合对象均为盘上既有实码，本目录**零拷贝零改动**，仅新增客户端组合件：

- `combo_client.py` — 单进程组合客户端：自动拉起两个 server 子进程，
  建立**两条独立 streamable-http 连接**，各自 tools/list 自举 + 各调 1 个工具，
  打印原样返回与耗时，受控收尾并验证双端口释放，回执落盘。

| 连接 | 被组合 server | 端口约定 | 调用工具 |
|------|--------------|---------|---------|
| A | `lab/ch26/identity_query_server.py --serve --mode fixed` | 8320（占用则 8322） | `query_users` |
| B | `lab/ch28/tools_ops_health.py --serve` | 8321（占用则 8323） | `run_health_check` |

## 复跑命令（在 mcp-book 仓根）

```
.venv/Scripts/python.exe lab/ch32/combo_client.py
```

退出码 0 = 双连接建立 + 双工具调用成功 + 双端口释放。全程约 12 秒。

## 回执

`output/xr-know-027/_work/receipts/ch32-combo-receipt.txt`（正式读数唯一事实源；
首跑 2026-12-21：python 3.10.11 / mcp==2.3.0 / spec 2026-07-28，双端口 8320/8321
主端口即中，双释放确认）。

## 口径与依赖

- 沿 ch31 bench 冻结口径：venv python 3.10.11 / mcp==2.3.0，零新增依赖
  （HTTP 客户端走 httpx2==2.14.0，ch28 先例）。
- 连接构式沿 ch26 编排形态裸 JSON-RPC modern 口径（`params._meta` 信封 +
  `MCP-Protocol-Version` / `MCP-Method` 头）；演示令牌由两 server 模块的
  `issue_token` 只读签发（内置演示值）。
- `.gitignore` 排除 `_work/` 与 `__pycache__/`（lab 约定同 ch31/bench）。
