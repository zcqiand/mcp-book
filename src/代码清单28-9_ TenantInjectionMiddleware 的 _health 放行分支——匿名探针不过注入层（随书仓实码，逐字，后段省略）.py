    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope.get("path") == "/health":
            # 基建端点不入功能树（冻结仓 app.py 先例）：匿名探针不过注入层，
            # 否则 401 会把纯探针挡在边缘——镜像冻结语义必须在装配位处理
            await self.app(scope, receive, send)
            return
        # 【省略 28-B】令牌校验、401 拒绝与租户上下文压栈复位段，见第 25/26/27 章同位清单