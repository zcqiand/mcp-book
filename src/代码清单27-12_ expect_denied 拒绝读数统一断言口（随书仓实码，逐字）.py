def expect_denied(label: str, url: str, name: str, arguments: dict, token: str, reason: str) -> dict:
    """写操作拒绝读数断言：结构化 denied=true + reason 逐字对上。"""
    kind, sc = probe_tool(label, url, name, arguments, token)
    assert kind == "ok", f"{label}> 写操作应返回结构化拒绝读数，实得 {kind}: {sc}"
    out = sc if isinstance(sc, dict) else {}
    assert out.get("denied") is True, f"{label}> 读数应 denied=true，实得 {out}"
    assert out.get("reason") == reason, f"{label}> 拒绝 reason 应为 {reason}，实得 {out.get('reason')}"
    return out