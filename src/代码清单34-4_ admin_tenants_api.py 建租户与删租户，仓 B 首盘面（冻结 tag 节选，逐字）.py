# admin_tenants_api.py：建租户（无鉴权写）与删租户（204 危险写）两端点（行 61-75、95-109，逐字）
@router.post(
    "/api/v1/admin/tenants",
    responses={
        200: {"model": Tenant, "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["admin-tenants"],
    response_model_by_alias=True,
)
async def admin_tenants_create_tenant(
    create_tenant_request: CreateTenantRequest = Body(None, description=""),
) -> Tenant:
    if not BaseAdminTenantsApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseAdminTenantsApi.subclasses[0]().admin_tenants_create_tenant(create_tenant_request)

# 中略：列表与详情两 GET 端点（行 78-92）

@router.delete(
    "/api/v1/admin/tenants/{id}",
    responses={
        204: {"description": "There is no content to send for this request, but the headers may be useful. "},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["admin-tenants"],
    response_model_by_alias=True,
)
async def admin_tenants_delete_tenant(
    id: StrictStr = Path(..., description=""),
) -> None:
    if not BaseAdminTenantsApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseAdminTenantsApi.subclasses[0]().admin_tenants_delete_tenant(id)