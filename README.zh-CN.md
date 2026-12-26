# MCP 从入门到项目实践 - 代码清单

[English](README.md) | [日本語](README.ja.md) | 简体中文 | [繁體中文](README.zh-TW.md) | [Deutsch](README.de.md) | [Español](README.es.md)

## 关于本书

《MCP 从入门到项目实践》面向被 M×N 适配反复消耗的工程团队：AI Agent 要接真实系统，每接一个工具就要为每套系统写一遍适配，协议认知停留在 hello-world 的团队撑不过生产环境的鉴权、事务与并发。本书以「协议认知 → 真实系统接入 → 生产化」为主线，按五卷 36 章走完一条完整路线：卷一卷二吃透 MCP 协议本身（JSON-RPC 消息层、stdio 与 Streamable HTTP 传输、会话生命周期、能力协商、鉴权与安全），卷三把一个建筑工程实验室管理系统完整 MCP 化（样品查询、检测记录流转、resources 报表、测试与可观测性），卷四把一个 SaaS 多租户身份平台 MCP 化（租户隔离、授权边界、审计与部署），卷五收在生产化与生态（性能与并发、网关组合、CI 质量门禁、REST 迁移方法论、上架与 AI 披露合规）。

全书对齐 MCP 规范 2026-07-28 revision，Python SDK 以 mcp==2.3.0 为基线逐项实测锁定；两个真实项目均为随书交付的可运行工程，每章以可跑的交付物收尾，实测读数零虚构。

读者画像：有 Python/FastAPI 基础、想让 AI Agent 操作真实业务系统的后端开发者，以及需要按工程标准建设工具层的 AI 应用工程师。不要求事先懂 MCP 协议，协议部分从 JSON-RPC 讲起；要求能读懂 Python 代码并有基本的命令行使用经验。

## 本书特点

- 两个真实系统完整 MCP 化：实验室管理系统（卷三，9 章）与 SaaS 多租户身份平台（卷四，7 章）从接入面设计走到部署验收，不是玩具 demo——写入类工具的事务与幂等、租户上下文隔离、授权边界两层判定都在真实代码里落净。
- 协议层讲透而不是略过：三大原语、JSON-RPC 消息层、双传输、会话与生命周期、能力协商与协议版本逐章对齐规范 revision，SDK 行为以实测读数为准、与规范条目互证。
- 工程化收口成体系：错误处理与可观测性、pytest-asyncio 测试、CI 质量门禁、性能与并发基准、网关与多 server 组合、REST 迁移方法论——工具层按工程标准验收，而不是「能跑就行」。
- 章级验证工程随书交付：随书仓按 lab/chNN/ 目录组织全书章级工程，各工程独立可运行；实测回执随仓归档，正文读数可逐条回对。
- 版本逐项实测锁定：mcp==2.3.0、FastAPI 及全部依赖以随书仓 version-lock.json 为唯一依据，PyPI 实测冻结，不凭记忆写 API。
- 交付面全覆盖：从开发、测试、部署到上架（KDP 电子与纸书）与 AI 内容披露合规，一条龙走完最后一公里。

## 案例仓库

| 仓库名 | 说明 |
| :--- | :--- |
| mcp-book | 随书工程仓：全书各章 lab 教学工程（lab/chNN/），各工程独立可运行，实测回执归档（https://github.com/zcqiand/mcp-book） |
| lab-management-system-fastapi | 项目一绑定案例仓：建筑工程实验室管理系统，冻结基线 v0.1.6-20261210（https://github.com/zcqiand/lab-management-system-fastapi） |
| saas-identity-platform-fastapi | 项目二绑定案例仓：SaaS 多租户多应用身份平台，冻结基线 v0.1.9-20261102（https://github.com/zcqiand/saas-identity-platform-fastapi） |

> 勘误与反馈：https://github.com/zcqiand/mcp-book/issues

## 代码清单说明

本书所有代码清单均收录于本目录，对应书稿中「代码清单 N-M」标题块。

### 运行环境

```bash
# 协议与 SDK 基线：MCP 规范 2026-07-28 revision；mcp==2.3.0（pip，含 mcp-types 同号包）
# Web 框架：FastAPI + Uvicorn；测试：pytest + pytest-asyncio；质量工具：ruff / mypy（钉版见 version-lock.json）
# 传输与调试：stdio / Streamable HTTP；MCP Inspector；Claude Desktop 作为 Host 实测客户端
# Python 与各依赖的安装要求以仓内各工程的 pyproject 与 README 为准；全部锁定版本清单见随书仓 version-lock.json

# 克隆随书仓
git clone https://github.com/zcqiand/mcp-book.git
cd mcp-book
```

### 目录结构

```
src/
├── 代码清单1-* … 代码清单34-*   # 第 1-34 章，共 121 个清单文件（命名「代码清单N-M_ 描述.扩展名」）
└── extracted_code_manifest.json   # 全部清单索引（title/lang/chapter_file/line/extracted_file/source）
```
