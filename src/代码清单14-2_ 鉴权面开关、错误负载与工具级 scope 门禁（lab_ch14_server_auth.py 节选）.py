# 鉴权面开关：build_server 按构造参数拨动。模块级旗标而非参数透传，
# 是因为工具 handler 里只拿得到 get_access_token() 的 contextvar——
# SDK 没有把「server 配置」传进 handler 的通道，旗标是同一套注册代码
# 兼容两种门配置的最短通路
AUTH_ENABLED = False


def error_payload(error_code: str, message: str, hint: str) -> str:
    """把结构化错误负载序列成 JSON 文本塞进 ToolError（ch12 同款写法）。

    为什么负载走 message 文本：2.3.0 实测 isError=true 的结果不带
    structuredContent（ch12 实锚），content 文本是模型唯一能读到的失败
    说明；字段名保持业务侧 snake_case 口径（W2 双轨）。
    """
    return json.dumps({"error_code": error_code, "message": message, "hint": hint}, ensure_ascii=False)


def require_scope(scope: str) -> AccessToken | None:
    """工具级 scope 门禁：路由级 403 之后的第二层。

    为什么不只用路由级 required_scopes：那是全体工具一刀切，做不到
    「读放行、写拒绝」。写操作单独收紧要在 handler 里逐工具核对——
    这正是最小权限原则的落点：每个工具只拿它完成职责所必需的授权。

    为什么带 AUTH_ENABLED 开关：对照实验要求两台 server 工具面逐字一致，
    唯一变量是鉴权配置——门禁逻辑只在鉴权面打开时生效，无鉴权对照
    server 上同一实现直接放行（首跑实测：不设开关会把基线读数也拦掉）。
    """
    if not AUTH_ENABLED:
        return None
    token = get_access_token()
    # 路由门禁在前，正常路径下 token 必非 None；防御分支只兜配置错误
    if token is None:
        raise ToolError(error_payload("SCOPE_DENIED", "本请求未携带有效凭据", "检查 Authorization 头"))
    if scope not in (token.scopes or []):
        raise ToolError(error_payload(
            "SCOPE_DENIED",
            f"scope 不足：本工具需要 {scope}，token 实际持有 {token.scopes}",
            "向签发方申请对应 scope 的新 token",
        ))
    return token