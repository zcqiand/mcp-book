def _run_item_members() -> dict:
    """自检项 members_ledger：成员台账可读且租户分布与预期一致（fail 级）。"""
    counts = {t: len(m) for t, m in DEMO_MEMBERS.items()}
    expect = {"tenant_a": 2, "tenant_b": 1}
    ok = counts == expect
    return {"item": "members_ledger", "status": "ok" if ok else "fail",
            "detail": f"成员台账可读 tenant_a={counts.get('tenant_a')} tenant_b={counts.get('tenant_b')}",
            "anchor": "saas impl/members_impl.py（演示面 lab 内存字典）"}


def _run_item_users() -> dict:
    """自检项 users_ledger：用户台账可读且状态字段取值合法（fail 级）。"""
    bad = [u["id"] for rows in DEMO_USERS.values() for u in rows if u.get("status") not in (0, 1)]
    total = sum(len(rows) for rows in DEMO_USERS.values())
    ok = total == 3 and not bad
    return {"item": "users_ledger", "status": "ok" if ok else "fail",
            "detail": f"用户台账 3 条（tenant_a=2 tenant_b=1）状态取值合法" + (f"，非法值={bad}" if bad else ""),
            "anchor": "saas impl/assemble.py user_status_from_db（演示面 lab 内存字典）"}


def _run_item_audit() -> dict:
    """自检项 audit_ledger：审计台账非空且 seq 连续（空/断号 = warn 级）。"""
    seqs = [e["seq"] for e in AUDIT_LOG]
    if not seqs:
        return {"item": "audit_ledger", "status": "warn",
                "detail": "台账为空，留痕连续性不可证（ch27 口径：拒绝也留痕）",
                "anchor": "saas impl/ 零审计模块（ch27 定义位，演示面 lab 内存列表）"}
    continuous = seqs == list(range(1, len(seqs) + 1))
    if not continuous:
        return {"item": "audit_ledger", "status": "warn",
                "detail": f"seq 断号：{seqs}", "anchor": "ch27 定义位（演示面 lab 内存列表）"}
    return {"item": "audit_ledger", "status": "ok",
            "detail": f"台账 {len(seqs)} 条，seq 1-{len(seqs)} 连续",
            "anchor": "ch27 定义位（演示面 lab 内存列表）"}


def _run_item_token() -> dict:
    """自检项 token_issuer：签发/校验回路 round-trip（fail 级）。"""
    try:
        tok = issue_token("tenant_a", "member-ops-a", expires_in=60)
        claims = jwt.decode(tok, DEMO_JWT_SECRET, algorithms=["HS256"],
                            audience=DEMO_ISSUER, issuer=DEMO_ISSUER)
        ok = claims.get("sub") == "member-ops-a"
    except jwt.InvalidTokenError:
        ok = False
    return {"item": "token_issuer", "status": "ok" if ok else "fail",
            "detail": "HS256 签发/校验回路 round-trip 通过" if ok else "令牌回路断",
            "anchor": "saas impl/security.py require_bearer（演示面 lab HS256）"}


def _run_item_projection() -> dict:
    """自检项 projection_gate：投影白名单无敏感字段混入（fail 级）。"""
    leak = [f for f in USER_SAFE_FIELDS if "password" in f or "secret" in f or "hash" in f]
    return {"item": "projection_gate", "status": "ok" if not leak else "fail",
            "detail": f"白名单 {len(USER_SAFE_FIELDS)} 字段零敏感混入" if not leak else f"敏感字段混入白名单：{leak}",
            "anchor": "第 26 章定义位（随书仓 lab/ch26 identity_query_server.py 投影面，演示面 lab 内存列表）"}


IN_TOOL_ITEMS = (_run_item_members, _run_item_users, _run_item_audit, _run_item_token, _run_item_projection)