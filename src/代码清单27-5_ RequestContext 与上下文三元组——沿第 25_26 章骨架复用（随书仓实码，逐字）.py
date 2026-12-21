# ---------------------------------------------------------------------------
# 注入层域件：逐字对齐冻结仓 impl/context.py 骨架（沿 ch25/ch26 实装件）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RequestContext:
    """单请求租户上下文（frozen，与冻结仓 RequestContext 同为不可变值对象）。"""

    tenant_key: str
    client_id: str


_CTX: ContextVar[RequestContext | None] = ContextVar("tenant_request_ctx", default=None)


def set_context(ctx: RequestContext) -> Any:
    """压栈当前请求上下文，返回 Token 交调用方 finally 复位（对齐 impl/context.py）。"""
    return _CTX.set(ctx)


def reset_context(token: Any) -> None:
    """复位到压栈前状态（对齐 impl/context.py reset_context）。"""
    _CTX.reset(token)


def get_context() -> RequestContext:
    """取当前请求上下文；缺失即 RuntimeError（对齐 impl/context.py 口径）。"""
    ctx = _CTX.get()
    if ctx is None:
        raise RuntimeError("租户上下文缺失——组合根中间件未装配，拒绝服务")
    return ctx