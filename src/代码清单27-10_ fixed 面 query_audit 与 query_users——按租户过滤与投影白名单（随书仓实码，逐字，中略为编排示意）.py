    @server.tool()
    def query_audit() -> list[dict[str, Any]]:
        # ……（中略：docstring 申报行，全文见随书仓 lab/ch27/tools_write.py）……
        ctx = get_context()
        return [e for e in AUDIT_LOG if e["tenant"] == ctx.tenant_key]

    @server.tool()
    def query_users() -> list[dict[str, Any]]:
        """查当前租户的用户清单——租户身份只读注入上下文，输出按安全投影白名单（沿 ch26 查询面体例）。"""
        ctx = get_context()
        rows = DEMO_USERS.get(ctx.tenant_key, [])
        return [project(row, USER_SAFE_FIELDS) for row in rows]