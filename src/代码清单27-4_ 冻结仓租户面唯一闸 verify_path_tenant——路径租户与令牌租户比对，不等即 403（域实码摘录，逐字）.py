def require_bearer(ctx: RequestContext, issuer: JwtIssuer) -> dict[str, object]:
    """取当前 Bearer 身份（springboot bearerJwtOrNull 的 fail-fast 版：无/坏 → 401）。"""
    header = ctx.request.headers.get("Authorization")
    if header is None or not header.startswith("Bearer "):
        raise InvalidCredentialsError("Bearer token required")
    return issuer.decode(header[len("Bearer ") :].strip())


def verify_path_tenant(ctx: RequestContext, tenant_id: str) -> uuid.UUID:
    """springboot TenantGuard 镜像：路径 tenantId 必须 = JWT tenant_id claim，不等 → 403。

    坏 UUID 不接（mirror springboot UUID.parse：ValueError 直接 500）。
    """
    claims = require_bearer(ctx, ctx.request.app.state.jwt)
    path_tenant = uuid.UUID(tenant_id)
    raw = claims.get("tenant_id")
    if raw != str(path_tenant):
        raise ForbiddenError(f"tenant mismatch: path={path_tenant} jwt={raw}")
    return path_tenant