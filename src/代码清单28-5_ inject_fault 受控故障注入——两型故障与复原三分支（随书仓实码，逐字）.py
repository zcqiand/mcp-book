    @server.tool()
    def inject_fault(fault: str) -> dict[str, Any]:
        """受控故障注入（教学演示面）：audit_wipe / projection_leak / restore。"""
        ctx = get_context()
        member = _ops_member(ctx)
        if member is None or "ops" not in member["roles"]:
            return {"denied": True, "reason": "role-not-authorized"}
        if fault == "audit_wipe":
            AUDIT_LOG.clear()
            return {"injected": "audit_wipe", "note": "审计台账已清空（预期 audit_ledger=warn）"}
        if fault == "projection_leak":
            USER_SAFE_FIELDS.append("password_hash")
            return {"injected": "projection_leak", "note": "白名单已混入敏感字段（预期 projection_gate=fail）"}
        if fault == "restore":
            AUDIT_LOG.clear()
            AUDIT_LOG.extend([dict(e) for e in _PRESET_AUDIT])
            USER_SAFE_FIELDS[:] = list(_SNAPSHOT["safe_fields"])
            return {"restored": True, "note": "演示态已复原（预期全绿）"}
        return {"denied": True, "reason": "unknown-fault", "fault": fault}