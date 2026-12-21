"""stdio 传输的 MCP server 样例：报文观察用最小服务（第 6 章示例）。

用 MCPServer 暴露两个工具：
- list_labs：返回实验室清单（延续第 4 章 lab 域，工具名同名但数据集独立）；
- echo_payload：原样回显客户端传入的 payload 字符串，
  专门用于在报文观察时对照请求 params 与响应 result 的字段。

运行方式（在 mcp-book 仓根）：
.venv/Scripts/python.exe lab/ch06/server_stdio.py
本文件自身不产生任何输出——stdio 传输下 server 的「输出」就是协议报文，
直接手跑只会挂住等客户端连接；用 lab/ch06/smoke_test.py 拉起验证。

依赖版本：mcp==2.3.0（协议基准 spec revision 2026-07-28）
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
from mcp.server import MCPServer

# 与 ch4 的 LABS 同名同内容但各自独立：本章演示重点是传输与报文，
# 不依赖 ch4 的模块，复制本章文件单独运行也不缺数据。
# 名录保持一致是为了让读者跨章对照工具名时不产生「换了业务」的困惑。
LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]

# 两个工具共用同一个 server 实例；name 进入 server 元数据，
# 客户端同时连接多个 server 时靠它区分来源。
server = MCPServer(name="lab-stdio")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    # 装饰器必须写成 @server.tool() 带括号调用（2.3.0 实测判例）：
    # 裸写 @server.tool 不带括号会在启动时抛 TypeError；
    # 整个漏写装饰器则静默缺席，工具不进枚举清单，
    # 6.5 节排障实录的 server_stdio_fault.py 就是漏写形态。
    return LABS


@server.tool()
def echo_payload(payload: str) -> str:
    """原样回显传入的 payload 字符串（报文观察用）。"""
    # 不做任何加工直接返回：客户端发的 payload 出现在请求 params.arguments，
    # 回显值出现在响应 result.content，一进一出正好覆盖报文两侧的字段对照。
    return payload


if __name__ == "__main__":
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起；
    # run() 阻塞运行，直到客户端断开连接。
    server.run(transport="stdio")
