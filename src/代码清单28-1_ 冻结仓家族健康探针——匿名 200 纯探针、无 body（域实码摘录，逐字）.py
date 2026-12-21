# 家族健康探针（contract-test fnReporter healthcheck 目标；rails health#show 镜像）。
# 基建端点不入功能树（rails 先例），匿名 200 纯探针、无 body、不泄运行面信息。
@app.get("/health", include_in_schema=False)
async def _health() -> Response:
    return Response(status_code=200)