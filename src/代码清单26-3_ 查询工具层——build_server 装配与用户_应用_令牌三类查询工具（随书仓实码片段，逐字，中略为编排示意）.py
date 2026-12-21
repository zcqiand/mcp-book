def build_server(mode: str) -> MCPServer:
    """按形态装配 MCPServer：vuln=改造前教学面（自报租户+整行返回）；fixed=堵漏面（上下文过滤+安全投影）。"""
    server = MCPServer(name="lab-identity-query", instructions="身份查询 tools 租户隔离实验（受控演示数据，教学用）")

    # ……（中略：vuln 分支 naive_query_users 改造前教学面，立危读数见清单 26-1）……

    @server.tool()
    def query_users() -> list[dict[str, Any]]:
        """查当前租户的用户清单——租户身份只读注入上下文，输出按安全投影白名单（受控演示数据）。"""
        ctx = get_context()
        rows = DEMO_IDENTITY.get(ctx.tenant_key, {}).get("users", [])
        return [project(row, USER_SAFE_FIELDS) for row in rows]

    @server.tool()
    def query_applications() -> list[dict[str, Any]]:
        """查当前租户的应用接入清单——租户身份只读注入上下文，输出按安全投影白名单（受控演示数据）。"""
        ctx = get_context()
        rows = DEMO_IDENTITY.get(ctx.tenant_key, {}).get("applications", [])
        return [project(row, APP_SAFE_FIELDS) for row in rows]

    @server.tool()
    def query_tokens() -> list[dict[str, Any]]:
        """查当前租户的访问令牌台账——租户身份只读注入上下文，输出按安全投影白名单（受控演示数据）。"""
        ctx = get_context()
        rows = DEMO_IDENTITY.get(ctx.tenant_key, {}).get("tokens", [])
        return [project(row, TOKEN_SAFE_FIELDS) for row in rows]

    @server.tool()
    def whoami() -> dict[str, str]:
        """回显当前请求注入的租户上下文，供逐请求隔离实测（受控演示数据）。"""
        ctx = get_context()
        return {"tenant_key": ctx.tenant_key, "client_id": ctx.client_id}

    return server