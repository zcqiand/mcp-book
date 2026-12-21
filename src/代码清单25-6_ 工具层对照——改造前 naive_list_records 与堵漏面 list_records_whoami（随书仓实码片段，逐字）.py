def build_server(mode: str) -> MCPServer:
    """按形态装配 MCPServer：vuln=改造前教学面（工具自报租户，不读上下文）；fixed=堵漏面（工具只读注入上下文）。"""
    server = MCPServer(name="lab-tenant-context", instructions="多租户上下文注入实验（受控演示数据，教学用）")

    if mode == "vuln":

        @server.tool()
        def naive_list_records(tenant_id: str) -> list[dict[str, str]]:
            """【改造前教学面】按调用方自报的租户参数取记录（受控演示数据）。

            Args:
                tenant_id: 调用方自报的租户标识（不做任何校验——这正是漏洞本体）
            """
            return list(DEMO_RECORDS.get(tenant_id, []))

        return server

    @server.tool()
    def list_records() -> list[dict[str, str]]:
        """取当前调用方所属租户的记录——租户身份只读组合根注入的上下文，工具不设租户参数（受控演示数据）。"""
        ctx = get_context()
        return list(DEMO_RECORDS.get(ctx.tenant_key, []))

    @server.tool()
    def whoami() -> dict[str, str]:
        """回显当前请求注入的租户上下文，供逐请求隔离实测（受控演示数据）。"""
        ctx = get_context()
        return {"tenant_key": ctx.tenant_key, "client_id": ctx.client_id}

    return server