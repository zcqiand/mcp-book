def build_server(*, authed: bool) -> MCPServer:
    """按鉴权开关构造 server，两台共用同一套工具注册。

    为什么用工厂而不是两个模块级 server：对照实验的公平性要求
    「改造前后工具面逐字一致」，唯一变量只能是鉴权配置——
    同一段注册代码保证这一点，读者 diff 两台 server 时差异只会在
    MCPServer 构造参数上。
    """
    token_verifier = None
    auth = None
    if authed:
        keys: dict[str, object] = {"HS256": DEMO_HS_SECRET}
        pem_path = os.environ.get(ENV_PUBLIC_PEM)
        if pem_path:
            # 编排形态把公钥 PEM 经环境变量递进来：签发方持私钥、server 只持
            # 公钥——RS256 的安全价值正是不共享签名能力本身
            keys["RS256"] = serialization.load_pem_public_key(open(pem_path, "rb").read())
        token_verifier = JwtTokenVerifier(keys, issuer=ISSUER, audience=AUDIENCE)
        auth = AuthSettings(
            issuer_url=AnyHttpUrl(ISSUER),
            resource_server_url=AnyHttpUrl(AUDIENCE),
            # 路由级门禁：进协议处理前先核对 records:read，与 token 无关的
            # 流量连工具清单都看不到（STAGE-3 实测 403）
            required_scopes=["records:read"],
            # aud 由验签器自行核对（decode 的 audience 参数）——关掉中间件的
            # resource 字段复检，避免两处重复配置口径打架
            validate_token_resource=False,
        )
    global AUTH_ENABLED
    AUTH_ENABLED = authed
    server = MCPServer(
        name="lab-query-auth" if authed else "lab-query-open",
        token_verifier=token_verifier,
        auth=auth,
    )

    @server.tool()
    def list_labs() -> list[dict[str, str]]:
        """返回全部实验室的清单（演示数据）。"""
        return LABS

    @server.tool()
    def get_test_records(lab_name: str | None = None) -> list[dict[str, str]]:
        """查询检测记录（演示数据）。

        Args:
            lab_name: 可选过滤条件，传实验室名则只返回该室的记录
        """
        require_scope("records:read")
        rows = list(TEST_RECORDS.values())
        if lab_name is not None:
            rows = [row for row in rows if row["lab_name"] == lab_name]
        return rows

    @server.tool()
    def delete_test_record(record_id: str) -> dict[str, object]:
        """删除一条检测记录（危险写操作演示；只作用于受控演示数据）。

        Args:
            record_id: 待删除的记录编号，须已入库
        """
        require_scope("records:write")
        if record_id not in TEST_RECORDS:
            raise ToolError(error_payload("RECORD_NOT_FOUND", f"记录编号不存在: {record_id}", "先用 get_test_records 取有效编号"))
        removed = TEST_RECORDS.pop(record_id)
        return {"status": "deleted", "record_id": record_id, "removed_item": removed["item"], "remaining": len(TEST_RECORDS)}

    return server