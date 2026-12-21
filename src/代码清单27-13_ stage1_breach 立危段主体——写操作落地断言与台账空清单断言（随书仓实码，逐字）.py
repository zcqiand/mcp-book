def stage1_breach(token_clerk: str) -> None:
    """STAGE-1 立危：普通成员停用管理员账号成功——租户面过了、角色面敞开、审计零留痕。"""
    print("=== STAGE-1 立危：vuln server（租户面断言 + 零授权 + 零审计）===")
    kind, sc = probe_tool(
        "S1", URL_VULN, "change_user_status_naive",
        {"tenant_id": "tenant_a", "user_id": "SU-A-001", "new_status": 0},
        token_clerk,
    )
    assert kind == "ok", f"改造前写操作应成功，实得 {kind}"
    out = sc if isinstance(sc, dict) else {}
    print(f"S1> 立危写操作已落地：SU-A-001 status {out.get('before')} → {out.get('after')}"
          f"（调用者=member-clerk-a 普通成员，目标=管理员账号 member-owner-a）")
    assert out.get("before") == 1 and out.get("after") == 0, "立危读数应为状态 1 → 0"
    kind, sc = probe_tool("S1", URL_VULN, "query_audit", {}, token_clerk)
    assert kind == "ok", f"query_audit 应成功，实得 {kind}"
    entries = rows_of(sc)
    print(f"S1> 审计台账查询 → {len(entries)} 条（写操作全程零留痕）")
    assert entries == [], "改造前写操作不得留下任何审计条目"
    print("PASS> 立危读数成立：租户面校验通过、角色面敞开、审计零留痕三缺同框")