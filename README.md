# MCP 从入门到项目实践 - 代码清单

## 关于本书

本书讲解 Model Context Protocol（MCP）的协议机制与工具层工程实践：从 JSON-RPC 2.0 与 M×N 集成难题出发，逐步在 FastAPI 存量系统旁长出可部署、可鉴权、可观测的 MCP server。目标读者为具备 Python 基础的后端与 AI 应用开发者。

## 案例仓库

本仓即随书仓（mcp-book），承载各章 lab 验证工程与书稿代码清单源文件。

## lab 目录约定

- 章级验证工程一律放 `lab/chNN/<工程名>/`，一章可含多个工程，各工程独立可运行。
- 构建产物与缓存不入库（见 .gitignore）。

## 运行环境

- Python 3.11（mcp SDK 要求 >=3.10）
- 第 4 章起引入 MCP Python SDK，冻结版本 mcp==2.3.0（协议基准 spec 2026-07-28 revision）
- 第 1 章 lab 示例为零第三方依赖的纯标准库实现
