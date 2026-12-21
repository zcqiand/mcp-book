# samples_api.py 全 6 端点：路由装饰器 + 函数签名
@router.get("/api/samples", tags=["samples"])            # 200 -> SamplesListSamples200Response
async def samples_list_samples(
    page: Optional[StrictInt] = Query(None, alias="page"),
    page_size: Optional[StrictInt] = Query(None, alias="pageSize"),
    receipt_id: Optional[StrictStr] = Query(None, alias="receiptId"),
    keyword: Optional[StrictStr] = Query(None, alias="keyword"),
) -> SamplesListSamples200Response:
    """分页：当前实现仅回显不切片，参照实现返回全量，无分页语义（pageSize 同）。"""

@router.post("/api/samples", tags=["samples"])           # 200 -> Sample
async def samples_create_sample(create_sample_request: CreateSampleRequest = Body(None)) -> Sample:

@router.get("/api/samples/{id}", tags=["samples"])       # 200 -> Sample
async def samples_get_sample(id: StrictStr = Path(...)) -> Sample:

@router.put("/api/samples/{id}", tags=["samples"])       # 200 -> Sample
async def samples_update_sample(id: StrictStr = Path(...), update_sample_request: UpdateSampleRequest = Body(None)) -> Sample:

@router.delete("/api/samples/{id}", tags=["samples"])    # 204 无响应体
async def samples_delete_sample(id: StrictStr = Path(...)) -> None:

@router.put("/api/samples/{id}/ext", tags=["samples"])   # 200 -> Sample
async def samples_update_sample_ext(id: StrictStr = Path(...), update_sample_ext_request: UpdateSampleExtRequest = Body(None)) -> Sample: