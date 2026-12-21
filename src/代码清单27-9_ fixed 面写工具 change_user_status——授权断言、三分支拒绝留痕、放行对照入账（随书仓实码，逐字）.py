    @server.tool()
    def change_user_status(user_id: str, new_status: int) -> dict[str, Any]:
        """变更用户状态（停用 0 / 启用 1）——写前授权断言 + 写前后对照入审计台账（受控演示数据）。

        Args:
            user_id: 目标用户标识（仅在本租户台账内查找）
            new_status: 目标状态（0=停用 / 1=启用）
        """
        ctx = get_context()
        member = DEMO_MEMBERS.get(ctx.client_id)
        if member is None:
            return {"denied": True, "reason": "caller-not-in-member-ledger"}
        # 授权断言：is_owner 属主权限差兑现 + tenant_admin 角色面（fail-closed，
        # 授权判断先于目标查找——不向无权者泄露目标存在性）
        if not (member["is_owner"] or "tenant_admin" in member["roles"]):
            entry = audit_entry(ctx, "change_user_status", user_id, None, None, "denied", "role-not-authorized")
            return {"denied": True, "reason": "role-not-authorized",
                    "detail": f"{member['display_name']} 角色面无变更权限"
                              f"（is_owner={member['is_owner']}，roles={member['roles']}）",
                    "audit_seq": entry["seq"]}
        row = next((u for u in DEMO_USERS.get(ctx.tenant_key, []) if u["id"] == user_id), None)
        if row is None:
            entry = audit_entry(ctx, "change_user_status", user_id, None, None, "denied", "target-not-in-tenant-ledger")
            return {"denied": True, "reason": "target-not-in-tenant-ledger", "audit_seq": entry["seq"]}
        before = row["status"]
        row["status"] = new_status
        entry = audit_entry(ctx, "change_user_status", user_id, before, new_status, "allowed", "-")
        return {"user_id": user_id, "before": before, "after": new_status, "audit_seq": entry["seq"]}