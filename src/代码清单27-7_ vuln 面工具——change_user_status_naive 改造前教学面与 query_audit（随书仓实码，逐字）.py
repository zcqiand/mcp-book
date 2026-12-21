    if mode == "vuln":

        @server.tool()
        def change_user_status_naive(tenant_id: str, user_id: str, new_status: int) -> dict[str, Any]:
            """【改造前教学面】按自报租户参数改用户状态：只做租户面断言
            （镜像冻结仓 verify_path_tenant），调用者角色不查、审计不留
            （受控演示数据）。

            Args:
                tenant_id: 调用方自报的租户标识（仅与令牌租户比对——这是唯一闸门）
                user_id: 目标用户标识
                new_status: 目标状态（0=停用 / 1=启用）
            """
            ctx = get_context()
            if tenant_id != ctx.tenant_key:
                # 租户面拒绝读数：结构化 denied+reason（不抛异常——SDK 工具层
                # 异常文本不透传消息面，拒绝读数要与放行读数同构可对账）
                return {"denied": True, "reason": "tenant-mismatch",
                        "path": tenant_id, "jwt": ctx.tenant_key}
            row = next((u for u in DEMO_USERS.get(tenant_id, []) if u["id"] == user_id), None)
            if row is None:
                return {"denied": True, "reason": "user-not-found", "user_id": user_id}
            before = row["status"]
            row["status"] = new_status
            return {"user_id": user_id, "before": before, "after": new_status}

        @server.tool()
        def query_audit() -> list[dict[str, Any]]:
            """查本租户审计台账——vuln 面恒为 0 条（写操作不留痕即漏洞本体）。"""
            ctx = get_context()
            return [e for e in AUDIT_LOG if e["tenant"] == ctx.tenant_key]

        return server