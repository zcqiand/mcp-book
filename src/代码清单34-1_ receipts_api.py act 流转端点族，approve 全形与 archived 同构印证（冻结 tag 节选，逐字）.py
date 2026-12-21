# receipts_api.py act 流转端点族：7 个 POST /act 端点中的 approve 与 archived（行 87-118，逐字；
# 其余 5 个端点 assigning/data-entry/issuance/receiving/review 形态同构，仅路径段与实现方法名不同）
@router.post(
    "/api/receipts/approve/act",
    responses={
        200: {"model": List[FlowActionResult], "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["receipts"],
    response_model_by_alias=True,
)
async def receipts_act_flow_approve(
    flow_action_request: FlowActionRequest = Body(None, description=""),
) -> List[FlowActionResult]:
    if not BaseReceiptsApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseReceiptsApi.subclasses[0]().receipts_act_flow_approve(flow_action_request)


@router.post(
    "/api/receipts/archived/act",
    responses={
        200: {"model": List[FlowActionResult], "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["receipts"],
    response_model_by_alias=True,
)
async def receipts_act_flow_archived(
    flow_action_request: FlowActionRequest = Body(None, description=""),
) -> List[FlowActionResult]:
    if not BaseReceiptsApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseReceiptsApi.subclasses[0]().receipts_act_flow_archived(flow_action_request)