# （编者注：节选自源文件。文件头 docstring、导入段、端口常量与演示数据
#  LABS 从略；演示数据与第 4/9/10 章逐字一致，跨章对照业务数据零变化。）

# _meta 信封键名（mcp_types/_types.py 常量字面）：每条请求自带协议版本与
# 客户端能力——2026-07-28 口径下能力协商发生在每条请求上，不在握手报文里
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"


class CityConfirm(BaseModel):
    """征求表单的 schema：spec 规定 elicitation 字段只允许原始类型。"""

    city: str


def ask_city(context: Context) -> Elicit[CityConfirm]:
    """resolver：arrange_visit 的 city 参数不由客户端直接给，向客户端征求。

    返回 Elicit 标记时框架走 InputRequired 多轮流程：先把征求打包进
    InputRequiredResult 返回，客户端补答后再跑一轮拿真结果——这正是
    spec 2026-07-28「server 不能主动调 client」下 multi-round-trip 的
    Resolve 新机制（旧 elicitation/create 服务端发起请求已不可用）。
    """
    return Elicit(message="请确认来访实验室所在城市", schema=CityConfirm)


@server.tool()
def arrange_visit(
    city: Annotated[CityConfirm, Resolve(ask_city)],
    guest: str,
) -> dict:
    """安排实验室来访（演示）：城市由 resolver 向客户端征求确认。

    参数类型取 schema 本体：resolver 产出即 CityConfirm（征求内容经
    schema 校验后整块注入），工具内取 .city 得原始值。
    """
    return {"visit_city": city.city, "guest": guest}


def envelope(client_capabilities: dict) -> dict:
    """构造 modern 请求的 params._meta 信封（键名字面与 SDK _make_modern_stamp 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "raw-probe", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: client_capabilities,
    }