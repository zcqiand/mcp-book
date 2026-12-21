def create_app(config: AppConfig, engine: Engine | None = None) -> FastAPI:
    """装配完整应用。测试注入内存 engine（mock-friendly）；生产从 config.database_url 建。

    认证域（批1）是内存目录不连库；engine 照 saas 镜像惰性创建，业务批（批2 起）接入。
    """
    db_engine = (
        engine
        if engine is not None
        else create_engine(normalize_database_url(config.database_url), pool_pre_ping=True)
    )
    app = FastAPI(title="建筑工程实验室管理系统", version="0.1.0")
    app.state.config = config
    app.state.engine = db_engine
    app.state.session_factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    ...
    for router in _ROUTERS:
        _relax_strict_query_ints(router)
        # 家族 DTO 序列化形状：springboot 逐 DTO @JsonInclude(NON_NULL) 镜像——
        # null 可选字段不落 JSON（T11 live 实证 GET receipt 无 issuedAt 键）。
        # include 复制路由时读 route 属性固化进 handler 闭包（include_router
        # 本身不收 exclude_none 参数；生成区零改动，挂属性即全局生效）。
        for route in router.routes:
            if isinstance(route, APIRoute):
                route.response_model_exclude_none = True
        app.include_router(router)