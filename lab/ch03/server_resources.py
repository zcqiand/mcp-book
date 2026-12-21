# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API）
"""最小 resources server：暴露一个只读资源，验证 resource 原语的注册与读取链路。"""

from mcp.server.mcpserver import MCPServer

server = MCPServer(name="resources-demo")


# resource 按 URI 寻址、不接受参数：内容始终由 server 侧定义，
# 与 tool 的「客户端按需传参计算」划清职责边界
@server.resource("stats://weekly")
def weekly_stats() -> str:
    """读取本周实验室运行周报。"""
    # 全部为演示数据：本章只验证 resource 的注册与读取链路
    return "本周收到样品 42 件，完成检测 35 件，合格率 96.9%，积压 7 件。"


if __name__ == "__main__":
    server.run(transport="stdio")
