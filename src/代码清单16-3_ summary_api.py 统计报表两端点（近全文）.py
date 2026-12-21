@router.get(
    "/api/summary",
    responses={
        200: {"model": SummaryData, "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["summary"],
    response_model_by_alias=True,
)
async def summary_get_report_summary(
    category_code: Optional[StrictStr] = Query(None, description="", alias="categoryCode"),
    date_from: Optional[StrictStr] = Query(None, description="", alias="dateFrom"),
    date_to: Optional[StrictStr] = Query(None, description="", alias="dateTo"),
) -> SummaryData:
    if not BaseSummaryApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseSummaryApi.subclasses[0]().summary_get_report_summary(category_code, date_from, date_to)


@router.get(
    "/api/summary/stats",
    responses={
        200: {"model": DashboardStats, "description": "The request has succeeded."},
        "default": {"model": ErrorResponse, "description": "An unexpected error response."},
    },
    tags=["summary"],
    response_model_by_alias=True,
)
async def summary_get_dashboard_stats(
) -> DashboardStats:
    if not BaseSummaryApi.subclasses:
        raise HTTPException(status_code=500, detail="Not implemented")
    return await BaseSummaryApi.subclasses[0]().summary_get_dashboard_stats()