def stage2_faults(token_ops: str) -> None:
    """STAGE-2：故障态对照——分级驱动 overall（warn 面与 fail 面各一读）。"""
    print("=== STAGE-2 故障态对照（注入 ×2）===")
    kind, sc = probe_tool("H2", "inject_fault", {"fault": "audit_wipe"}, token_ops)
    assert kind == "ok" and (sc or {}).get("injected") == "audit_wipe", f"注入应成功：{sc}"
    print("H2> 注入 audit_wipe：审计台账已清空")
    kind, sc = probe_tool("H2", "run_health_check", {}, token_ops)
    out = sc if isinstance(sc, dict) else {}
    audit = [it for it in out.get("items", []) if it["item"] == "audit_ledger"]
    print(f"H2> 巡检 → overall={out.get('overall')}（audit_ledger={audit[0]['status']}：{audit[0]['detail']}）")
    assert out.get("overall") == "warn" and audit[0]["status"] == "warn", f"空台账应 warn：{out}"
    kind, sc = probe_tool("H2", "inject_fault", {"fault": "projection_leak"}, token_ops)
    assert kind == "ok" and (sc or {}).get("injected") == "projection_leak", f"注入应成功：{sc}"
    print("H2> 注入 projection_leak：白名单混入 password_hash")
    kind, sc = probe_tool("H2", "run_health_check", {}, token_ops)
    out = sc if isinstance(sc, dict) else {}
    proj = [it for it in out.get("items", []) if it["item"] == "projection_gate"]
    graded = out.get("graded", {})
    print(f"H2> 巡检 → overall={out.get('overall')}（ok {graded.get('ok')} / warn {graded.get('warn')} / fail {graded.get('fail')}）")
    print(f"H2> [{proj[0]['status']}] projection_gate {proj[0]['detail']}")
    assert out.get("overall") == "fail" and proj[0]["status"] == "fail" and graded.get("fail") == 1, f"泄露应 fail：{out}"
    print("PASS> 分级驱动成立：warn 面（留痕断档）与 fail 面（安全破）两级读数齐")