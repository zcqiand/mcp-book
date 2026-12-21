# receipts_api.py 同族两端点（行 258-290，逐字）：流转历史查询落第一批，任务指派落第二批
@router.get(
    "/api/receipts/{id}/history",
    responses={
        200: {"model": List[FlowHistoryEntry], "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["receipts"],
    response_model_by_alias=True,
)
async def receipts_get_receipt_history(
    id: StrictStr = Path(..., description=""),
) -> List[FlowHistoryEntry]:
    if not BaseReceiptsApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseReceiptsApi.subclasses[0]().receipts_get_receipt_history(id)


@router.put(
    "/api/receipts/{id}/task",
    responses={
        200: {"model": SampleReceipt, "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["receipts"],
    response_model_by_alias=True,
)
async def receipts_assign_task(
    id: StrictStr = Path(..., description=""),
    assign_task_request: AssignTaskRequest = Body(None, description=""),
) -> SampleReceipt:
    if not BaseReceiptsApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseReceiptsApi.subclasses[0]().receipts_assign_task(id, assign_task_request)