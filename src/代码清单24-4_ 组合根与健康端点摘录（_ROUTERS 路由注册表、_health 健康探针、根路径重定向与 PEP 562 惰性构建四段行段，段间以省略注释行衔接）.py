_ROUTERS = (
    admin_clients_api_router,
    admin_tenants_api_router,
    auth_api_router,
    client_menus_api_router,
    clients_api_router,
    me_api_router,
    oauth_api_router,
    tenant_applications_api_router,
    tenant_members_api_router,
    tenant_role_menus_api_router,
    tenant_roles_api_router,
)
# ...（中略）...
    # 家族健康探针（contract-test fnReporter healthcheck 目标；rails health#show 镜像）。
    # 基建端点不入功能树（rails 先例），匿名 200 纯探针、无 body、不泄运行面信息。
    @app.get("/health", include_in_schema=False)
    async def _health() -> Response:
        return Response(status_code=200)
# ...（中略）...
    # 基建：根路径默认跳转 Swagger UI（REQ-2026-007 T-1；/health 同类基建端点，
    # 不入契约面不入功能树）。include_in_schema=False 不污染 openapi schema（AC-4）；
    # 307 临时重定向：浏览器匿名 GET 直达 /docs，契约端点零影响（跳转只占根路径）。
    @app.get("/", include_in_schema=False)
    async def _root_redirect() -> RedirectResponse:
        return RedirectResponse(url="/docs", status_code=307)
# ...（中略）...
_APP: FastAPI | None = None


def __getattr__(name: str) -> FastAPI:
    """PEP 562：``app`` 惰性构建（读 env fail-fast 在首次访问，不在 import）。"""
    if name == "app":
        global _APP
        if _APP is None:
            _APP = create_app(AppConfig.from_env())
        return _APP
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")