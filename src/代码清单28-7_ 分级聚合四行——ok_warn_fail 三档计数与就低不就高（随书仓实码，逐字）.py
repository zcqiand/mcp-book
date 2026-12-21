        items = [fn() for fn in IN_TOOL_ITEMS]
        graded = {s: sum(1 for it in items if it["status"] == s) for s in ("ok", "warn", "fail")}
        overall = "fail" if graded["fail"] else ("warn" if graded["warn"] else "ok")
        return {"overall": overall, "graded": graded, "items": items, "actor": ctx.client_id}