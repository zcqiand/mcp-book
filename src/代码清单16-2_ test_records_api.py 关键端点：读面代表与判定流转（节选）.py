# test_records_api.py 全 6 端点中的两个关键端点：GET 列表（读面代表）+ PATCH verdict（判定流转）
@router.get("/api/test-records", tags=["test-records"])   # 200 -> TestRecordsListTestRecords200Response
async def test_records_list_test_records(
    page: Optional[StrictInt] = Query(None, alias="page"),
    page_size: Optional[StrictInt] = Query(None, alias="pageSize"),
    sample_id: Optional[StrictStr] = Query(None, alias="sampleId"),
    parameter_code: Optional[StrictStr] = Query(None, alias="parameterCode"),
) -> TestRecordsListTestRecords200Response:
    """分页：当前实现仅回显不切片，参照实现返回全量，无分页语义（pageSize 同）。"""

@router.patch("/api/test-records/{id}/verdict", tags=["test-records"])   # 200 -> TestRecord
async def test_records_set_verdict(
    id: StrictStr = Path(...),
    test_records_set_verdict_request: TestRecordsSetVerdictRequest = Body(None),
) -> TestRecord:

# 同文件其余 4 端点：POST /api/test-records -> TestRecord；GET /api/test-records/{id} -> TestRecord；
# PUT /api/test-records/{id} -> TestRecord；DELETE /api/test-records/{id} -> 204（签名样式与上同）