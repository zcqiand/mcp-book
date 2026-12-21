# 内存审计台账：fixed 面写前后对照与决策全部入账（拒绝也留痕）；
# vuln 面代码路径从不 append——台账恒空即「写操作零留痕」的漏洞本体。
# 审计日志词面为本章定义位（glossary defined_at=27；冻结仓 impl/ 零命中）。
AUDIT_LOG: list[dict[str, Any]] = []


def audit_entry(ctx: RequestContext, action: str, target: str, before: Any,
                after: Any, decision: str, reason: str) -> dict[str, Any]:
    """落一条审计台账：who/when/what/前后对照/决策/理由七件齐。"""
    entry = {
        "seq": len(AUDIT_LOG) + 1,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "actor": ctx.client_id,
        "tenant": ctx.tenant_key,
        "action": action,
        "target": target,
        "before": before,
        "after": after,
        "decision": decision,
        "reason": reason,
    }
    AUDIT_LOG.append(entry)
    return entry