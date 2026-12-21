# source=src/saas_identity_platform_fastapi/app.py（saas-identity-platform-fastapi @ v0.1.9-20261102）
# ...（中略：L129-135 为 CORS 白名单中间件装配段，与本段共两层中间件）...
    @app.middleware("http")
    async def _request_context(
        request: Request[State], call_next: Callable[[Request[State]], Awaitable[Response]]
    ) -> Response:
        session = request.app.state.session_factory()
        token = set_context(
            RequestContext(request=request, session=session, config=request.app.state.config)
        )
        try:
            response = await call_next(request)
        finally:
            reset_context(token)
            session.close()