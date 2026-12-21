"""教材故意故障件：echo_payload 未注册，用于 6.5 节排障实录，禁当正件运行。

与正件 lab/ch06/server_stdio.py 的唯一差异：
echo_payload 少了 @server.tool() 装饰器，函数仍然定义了，
但 SDK 不会把它登记进工具清单——客户端 list_tools 只能看到 list_labs，
调用 echo_payload 会报「工具不存在」。

这正是装饰器注册模式的排障要点：函数定义成功不等于工具注册成功，
「代码里有这个函数」和「协议里有这个工具」是两回事。

依赖版本：mcp==2.3.0（协议基准 spec revision 2026-07-28）
"""

from mcp.server import MCPServer

LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]

server = MCPServer(name="lab-stdio")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    return LABS


# 故障点：这里故意没有 @server.tool()。
# echo_payload 只是模块内的普通函数，SDK 从未收到注册请求，
# list_tools 清单里不会有它，call_tool("echo_payload") 必然失败。
def echo_payload(payload: str) -> str:
    """原样回显传入的 payload 字符串（报文观察用）。"""
    return payload


if __name__ == "__main__":
    server.run(transport="stdio")
