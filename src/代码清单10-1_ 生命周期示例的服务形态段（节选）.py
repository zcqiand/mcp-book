# （编者注：节选自源文件。文件头 docstring、演示数据 LABS、工具注册
#  list_labs、wait_for_port 四段从略；LABS 数据与 list_labs 的名称、
#  docstring、返回与第 4/9 章一致，文件头为本章新写，list_labs 注释
#  为本章精简；工具面本章只保留 list_labs 一个只读工具，常驻段读数够用。）

def run_serve(port: int) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    # session_idle_timeout / max_sessions 是传输层会话管理器参数面
    # （清单 9-2 实锚 run_streamable_http_async keyword-only 参数）。
    # 这里显式写出 SDK 默认值 1800/10000，让读者在清单上看到参数面
    # 全貌；2026-07-28 口径下 modern 流量不走会话管理器，这两个参数
    # 只作用于握手期口径的兼容流量（无版本头或握手期头值，回执读数在案）。
    server.run(
        transport="streamable-http",
        host=HOST,
        port=port,
        streamable_http_path="/mcp",
        session_idle_timeout=1800,
        max_sessions=10000,
    )