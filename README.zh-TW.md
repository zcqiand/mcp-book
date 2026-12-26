# MCP 從入門到專案實踐 - 程式碼清單

[English](README.md) | [日本語](README.ja.md) | [简体中文](README.zh-CN.md) | 繁體中文 | [Deutsch](README.de.md) | [Español](README.es.md)

## 關於本書

《MCP 從入門到專案實踐》面向被 M×N 適配反覆消耗的工程團隊：AI Agent 要接真實系統，每接一個工具就要為每套系統寫一遍適配，協議認知停留在 hello-world 的團隊撐不過生產環境的鑑權、事務與併發。本書以「協議認知 → 真實系統接入 → 生產化」為主線，按五卷 36 章走完一條完整路線：捲一捲二吃透 MCP 協議本身（JSON-RPC 訊息層、stdio 與 Streamable HTTP 傳輸、會話生命週期、能力協商、鑑權與安全），卷三把一個建築工程實驗室管理系統完整 MCP 化（樣品查詢、檢測記錄流轉、resources 報表、測試與可觀測性），卷四把一個 SaaS 多租戶身份平臺 MCP 化（租戶隔離、授權邊界、審計與部署），卷五收在生產化與生態（效能與併發、閘道器組合、CI 質量門禁、REST 遷移方法論、上架與 AI 披露合規）。

全書對齊 MCP 規範 2026-07-28 revision，Python SDK 以 mcp==2.3.0 為基線逐項實測鎖定；兩個真實專案均為隨書交付的可執行工程，每章以可跑的交付物收尾，實測讀數零虛構。

讀者畫像：有 Python/FastAPI 基礎、想讓 AI Agent 操作真實業務系統的後端開發者，以及需要按工程標準建設工具層的 AI 應用工程師。不要求事先懂 MCP 協議，協議部分從 JSON-RPC 講起；要求能讀懂 Python 程式碼並有基本的指令列使用經驗。

## 本書特點

- 兩個真實系統完整 MCP 化：實驗室管理系統（卷三，9 章）與 SaaS 多租戶身份平臺（卷四，7 章）從接入面設計走到部署驗收，不是玩具 demo——寫入類工具的事務與冪等、租戶上下文隔離、授權邊界兩層判定都在真實程式碼裡落淨。
- 協議層講透而不是略過：三大原語、JSON-RPC 訊息層、雙傳輸、會話與生命週期、能力協商與協議版本逐章對齊規範 revision，SDK 行為以實測讀數為準、與規範條目互證。
- 工程化收口成體系：錯誤處理與可觀測性、pytest-asyncio 測試、CI 質量門禁、效能與併發基準、閘道器與多 server 組合、REST 遷移方法論——工具層按工程標準驗收，而不是「能跑就行」。
- 章級驗證工程隨書交付：隨書倉按 lab/chNN/ 目錄組織全書章級工程，各工程獨立可執行；實測回執隨倉歸檔，正文讀數可逐條回對。
- 版本逐項實測鎖定：mcp==2.3.0、FastAPI 及全部依賴以隨書倉 version-lock.json 為唯一依據，PyPI 實測凍結，不憑記憶寫 API。
- 交付面全覆蓋：從開發、測試、部署到上架（KDP 電子與紙書）與 AI 內容披露合規，一條龍走完最後一公里。

## 案例倉庫

| 倉庫名 | 說明 |
| :--- | :--- |
| mcp-book | 隨書工程倉：全書各章 lab 教學工程（lab/chNN/），各工程獨立可執行，實測回執歸檔（https://github.com/zcqiand/mcp-book） |
| lab-management-system-fastapi | 專案一繫結案例倉：建築工程實驗室管理系統，凍結基線 v0.1.6-20261210（https://github.com/zcqiand/lab-management-system-fastapi） |
| saas-identity-platform-fastapi | 專案二繫結案例倉：SaaS 多租戶多應用身份平臺，凍結基線 v0.1.9-20261102（https://github.com/zcqiand/saas-identity-platform-fastapi） |

> 勘誤與反饋：https://github.com/zcqiand/mcp-book/issues

## 程式碼清單說明

本書所有程式碼清單均收錄於本目錄，對應書稿中「程式碼清單 N-M」標題塊。

### 執行環境

```bash
# 协议与 SDK 基线：MCP 规范 2026-07-28 revision；mcp==2.3.0（pip，含 mcp-types 同号包）
# Web 框架：FastAPI + Uvicorn；测试：pytest + pytest-asyncio；质量工具：ruff / mypy（钉版见 version-lock.json）
# 传输与调试：stdio / Streamable HTTP；MCP Inspector；Claude Desktop 作为 Host 实测客户端
# Python 与各依赖的安装要求以仓内各工程的 pyproject 与 README 为准；全部锁定版本清单见随书仓 version-lock.json

# 克隆随书仓
git clone https://github.com/zcqiand/mcp-book.git
cd mcp-book
```

### 目錄結構

```
src/
├── 代码清单1-* … 代码清单34-*   # 第 1-34 章，共 121 个清单文件（命名「代码清单N-M_ 描述.扩展名」）
└── extracted_code_manifest.json   # 全部清单索引（title/lang/chapter_file/line/extracted_file/source）
```
