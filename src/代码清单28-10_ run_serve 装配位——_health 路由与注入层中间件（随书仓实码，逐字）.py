def run_serve(port: int) -> None:
    """服务形态：阻塞常驻，直到编排形态发来退出信号。"""
    server = _build_server()
    mcp_asgi = server.streamable_http_app()
    session_manager = server._lowlevel_server._session_manager
    app = Starlette(
        routes=[
            Route("/health", health_endpoint),
            Mount("/", app=mcp_asgi),
        ],
        middleware=[Middleware(TenantInjectionMiddleware)],
        lifespan=lambda _app: session_manager.run(),
    )
    uvicorn.run(app, host=HOST, port=port, log_level="warning")