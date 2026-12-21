# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API）
"""最小 tools server：只暴露一个工具，验证 tool 原语的注册与调用链路。"""

from mcp.server.mcpserver import MCPServer

# v2 起 FastMCP 已更名为 MCPServer：旧导入路径 mcp.server.fastmcp 在 2.x 直接报错，
# 必须从 mcp.server.mcpserver 导入
server = MCPServer(name="tools-demo")


@server.tool()
def get_sample_count(lab_name: str) -> dict:
    """查询某实验室本周收到的样品数量。

    Args:
        lab_name: 实验室名称
    """
    # 42 为演示数据：本章只验证原语链路是否打通，不接真实数据源
    return {"lab_name": lab_name, "sample_count": 42}


if __name__ == "__main__":
    # v2 把传输配置移入 run()：stdio 由客户端以子进程方式拉起，是本地集成默认通道
    server.run(transport="stdio")
