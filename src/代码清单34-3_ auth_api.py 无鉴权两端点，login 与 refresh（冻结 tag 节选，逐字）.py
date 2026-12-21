# auth_api.py 无鉴权两端点（行 49-63、148-162，逐字；实现层均外呼身份平台上游）
@router.post(
    "/api/auth/login",
    responses={
        200: {"model": LoginResponse, "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["auth"],
    response_model_by_alias=True,
)
async def auth_login(
    login_request: LoginRequest = Body(None, description=""),
) -> LoginResponse:
    if not BaseAuthApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseAuthApi.subclasses[0]().auth_login(login_request)

# 中略：logout、me、menus、native-login、permissions 各端点（行 66-146）

@router.post(
    "/api/auth/refresh",
    responses={
        200: {"model": LoginResponse, "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["auth"],
    response_model_by_alias=True,
)
async def auth_refresh(
    refresh_token_request: RefreshTokenRequest = Body(None, description=""),
) -> LoginResponse:
    if not BaseAuthApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseAuthApi.subclasses[0]().auth_refresh(refresh_token_request)