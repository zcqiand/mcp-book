@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    # 装饰器写法注意：2.3.0 必须 @server.tool() 带括号调用，裸写
    # @server.tool 会在注册阶段抛 TypeError（v1 FastMCP 允许裸用，迁移易踩）。
    # 函数名与 docstring 直接成为工具名与描述；返回类型标注
    # list[dict[str, str]] 由 SDK 解析进工具元数据，客户端可据此渲染。
    return LABS