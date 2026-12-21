# lab/ch05/client_config —— 客户端配置样例

测量日：2026-12-16。两个样例对应第 5 章的两款客户端接入配置。

## claude_code_mcp.json

Claude Code 的项目级接入配置样例，与随书仓根 `.mcp.json` 同构（实测由
`claude mcp add --scope project lab-query -- .venv/Scripts/python.exe lab/ch04/server.py`
生成，字段为 `type` / `command` / `args` / `env`）。

放置位置：随书仓根，文件名固定为 `.mcp.json`。`command` 与 `args` 用相对路径，
相对的是仓根工作目录——在仓根目录下启动 `claude` 即可解析；`env` 留空对象
表示不注入额外环境变量。

替换点：无需替换（相对路径口径）；若你的 Python 虚拟环境不在 `.venv/`，
改 `command` 一处即可。

## claude_desktop_config.example.json

Claude Desktop 的配置样例，`mcpServers` 结构，`command` / `args` 为绝对路径示例。

放置位置：`%APPDATA%\Claude\claude_desktop_config.json`
（Windows；macOS 为 `~/Library/Application Support/Claude/claude_desktop_config.json`）。

替换点：两处 `C:\path\to\mcp-book\...` 换成你本机随书仓的实际绝对路径
（Desktop 不按仓根相对路径解析，必须写绝对路径）。

## 实测口径说明

- Claude Code 侧字段名以 `claude mcp add` / `claude mcp get` 实测输出为准
  （Claude Code CLI 2.1.332，2026-12-16）。
- 本测量机未安装 Claude Desktop（`%APPDATA%\Claude` 目录不存在），
  Desktop 样例按官方文档公开的 `mcpServers` 配置结构给出，未做装机实测；
  读者以安装时点的官方文档为准，字段名如有出入以客户端实测为准。
- Claude Code 的项目级 `.mcp.json` 服务器在交互模式下首次使用需在客户端内
  批准（`claude mcp get` 显示 Pending approval）；无头模式可用
  `--mcp-config .mcp.json` 显式加载，实测可直连调用。
