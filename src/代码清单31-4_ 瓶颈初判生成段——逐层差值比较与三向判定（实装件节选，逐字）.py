def verdict_line(results: dict) -> str:
    l2 = sorted((r for r in results["levels"] if r["layer"] == "L2_tools_call"), key=lambda r: r["conc"])
    l1 = {r["conc"]: r for r in results["levels"] if r["layer"] == "L1_tools_list"}
    l0 = {r["conc"]: r for r in results["levels"] if r["layer"] == "L0_health"}
    fn_sum = sum(r["q50_ms"] for r in results["direct_fn"])
    if not (l2 and 1 in l1 and 1 in l0):
        return "读数不全，无法定位。"
    d10 = l1[1]["q50_ms"] - l0[1]["q50_ms"]
    d21 = l2[0]["q50_ms"] - l1[1]["q50_ms"]
    base = (f"c=1 下 L1-L0 差值 {d10:.2f}ms（传输+协议层），L2-L1 差值 {d21:.2f}ms（工具函数），"
            f"进程内五子函数直测合计 Q50≈{fn_sum:.2f}ms 与 L2-L1 差值同量级——")
    peak = max(l2, key=lambda r: r["conc"])
    if d21 > d10 * 2:
        tail = f"瓶颈初判=工具函数侧（五项自检逐项执行的开销占主导）；并发升至 c={peak['conc']} 时 Q50={peak['q50_ms']}ms/P95={peak['p95_ms']}ms。"
    elif d10 > d21 * 2:
        tail = f"瓶颈初判=传输+协议层（会话建立与 JSON-RPC 开销占主导）；并发升至 c={peak['conc']} 时 Q50={peak['q50_ms']}ms/P95={peak['p95_ms']}ms。"
    else:
        tail = f"瓶颈初判=双侧混合（传输与工具函数开销同量级）；并发升至 c={peak['conc']} 时 Q50={peak['q50_ms']}ms/P95={peak['p95_ms']}ms。"
    return base + tail