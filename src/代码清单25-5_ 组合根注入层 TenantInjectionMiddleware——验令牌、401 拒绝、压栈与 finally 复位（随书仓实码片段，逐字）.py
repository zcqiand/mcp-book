# ---------------------------------------------------------------------------
# 组合根注入层：纯 ASGI 中间件，压栈/复位骨架对齐冻结仓 app.py L143-155
# ---------------------------------------------------------------------------


class TenantInjectionMiddleware:
    """HTTP 边缘注入租户上下文：验令牌 → set_context → 放行 → finally 复位。

    拒绝读数分两态：无令牌/坏令牌在本层直接 401（token 校验面），请求
    根本到不了工具层；令牌合法但读他租户，则由工具层按注入上下文过滤
    （越权面）。两态在读数上分立。
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers") or []}
        claims = decode_demo_token(headers.get(b"authorization", b"").decode("latin-1"))
        if claims is None:
            response = JSONResponse(
                {"error": {"code": "UNAUTHORIZED", "message": "令牌缺失、坏签或过期"}},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        ctx = RequestContext(tenant_key=claims["tenant_key"], client_id=str(claims.get("sub", "")))
        token = set_context(ctx)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_context(token)