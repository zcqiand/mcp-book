# 故障点：这里故意没有 @server.tool()。
# echo_payload 只是模块内的普通函数，SDK 从未收到注册请求，
# list_tools 清单里不会有它，call_tool("echo_payload") 必然失败。
def echo_payload(payload: str) -> str:
    """原样回显传入的 payload 字符串（报文观察用）。"""
    return payload