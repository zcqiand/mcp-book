# frontend_bind_meta_api.py 唯一端点（行 36-48，逐字；行 1-35 为导入与 impl 包扫描，略）
@router.get(
    "/api/_frontend-bind/snapshot",
    responses={
        200: {"model": FrontendBindMetaFrontendBindSnapshot, "description": "The request has succeeded."},
    },
    tags=["frontend-bind-meta"],
    response_model_by_alias=True,
)
async def frontend_bind_meta_get_frontend_bind_snapshot(
) -> FrontendBindMetaFrontendBindSnapshot:
    if not BaseFrontendBindMetaApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseFrontendBindMetaApi.subclasses[0]().frontend_bind_meta_get_frontend_bind_snapshot()