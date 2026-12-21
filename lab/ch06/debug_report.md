# MCP Inspector 调试报告（六栏模板）

> 用法：接入层检查（第 5 章 5.5 节排查顺序）通过而工具仍不生效时，按第 6 章 6.5 节动线排障，逐栏填写本报告。六栏与具体 server 无关，换任意 server 填法不变。下方「示范」一节用第 6 章排障实录逐栏回填，供对照；使用时删除示范节。

## 模板

### 1. 故障现象

- 工具层哪里不生效（哪个工具、什么表现）：
- 接入层检查结果（5.5 节排查顺序逐条结论）：
- 已排除项：

### 2. 复现命令

- Inspector 连接命令（完整，照抄可复现）：
- server 启动路径（被拉起的脚本与参数）：

### 3. Inspector 读数

- 读数来自哪个动作（initialize / tools/list / tools/call）：
- 关键读数（逐字转录）：

### 4. 源码对拍

- 报文证据指向的文件与位置：
- 报文与源码的对照结论：

### 5. 修复动作

- （逐条列出，一行改动也单独立条）

### 6. 复跑验证

- 修复后重新核对的读数：
- 读数与预期的对应关系：

---

## 示范：第 6 章排障实录回填

### 1. 故障现象

echo_payload 在对话中不可用（模型报没有可用的工具，实际是枚举里缺这一条）；接入状态显示正常。接入层检查通过：配置在位、命令可执行、Python 3.10.11 与 mcp==2.3.0 环境齐全、server 能被拉起，连接状态正常。

### 2. 复现命令

- Inspector：`npx --yes @modelcontextprotocol/inspector --cli .venv/Scripts/python.exe lab/ch06/server_stdio_fault.py --method tools/list`（cwd=mcp-book 仓根）
- server：`lab/ch06/server_stdio_fault.py`（经上面的命令由 Inspector 拉起）

### 3. Inspector 读数

- 动作：tools/list。
- 关键读数：枚举仅含 list_labs，echo_payload 整条缺席（书内清单 6-3）；同一请求对正件（server_stdio.py）返回两条工具（书内清单 6-2）。

### 4. 源码对拍

- 位置：`lab/ch06/server_stdio_fault.py`，echo_payload 函数定义上方。
- 结论：函数完整存在，但缺少 @server.tool() 注册装饰器；正件同名函数有装饰器（书内清单 6-4 差异段）。

### 5. 修复动作

- 在 echo_payload 定义上方补回 @server.tool() 装饰器（改动一行，补回后与正件逐字一致）。

### 6. 复跑验证

- Inspector 复跑：tools/list 恢复两条工具（清单 6-2 形态），tools/call echo_payload 回显正常、isError=false。
- 冒烟脚本对跑（书内清单 6-5）：正件 TOOL 计数 2、故障件计数 1，区分成立。
