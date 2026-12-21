# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
# 注意导入路径：v2 把类名改为 MCPServer 并放在 mcp.server 命名空间下，
# v1 的 mcp.server.fastmcp 旧路径在 v2 只保留迁移指引，不再可用。
from mcp.server import MCPServer

# ……（中略：演示数据常量与两个工具函数注册，与清单 9-2 对应部分逐字一致）

# 两个工具共用同一个 server 实例；name 进入 server 元数据，
# 客户端同时连接多个 server 时靠它区分来源。
server = MCPServer(name="lab-query")

# ……（中略：list_labs 与 get_test_records 两个工具函数，见第 4 章）

if __name__ == "__main__":
    # 守卫的作用：本文件被 import（如测试复用数据常量）时不启动服务，
    # 只有作为脚本执行才进入服务循环。
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起（第 6 章展开）；
    # run() 阻塞运行，直到客户端断开连接。
    server.run(transport="stdio")