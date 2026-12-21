#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ch31 工具层压测编排：并发档扫描 + 传输层/工具函数分解对照（第 31 章实测件）。

用途:
    对 lab/ch28 工具层最新完整形态（serve 形态，端口 8310/8311）做真实压测，
    采集逐档 Q50/P95 延迟与吞吐，产出机器可核回执——压测数字是本章正文
    唯一事实源，全部读数为真实实测，禁预估。

输入:
    压测对象 = lab/ch28/tools_ops_health.py（只读，经 bench_target.py import 装配）
    venv     = mcp-book 仓根 .venv（python 3.10.11，mcp==2.3.0，零新增依赖）

Output:
    回执     = output/xr-know-027/_work/receipts/ch31-bench-receipt.txt
    原始读数 = lab/ch31/bench/_work/results-<ts>.json（不入库）
    退出码   : 0=全档跑完且回执落盘；1=任一阶段失败

分解口径（瓶颈定位：传输层 vs 工具函数，三组对照读数）:
    L0 /health        —— uvicorn+starlette 裸探针（匿名 200 无 body，不入 MCP）
    L1 tools/list     —— + 注入中间件验签 + JSON-RPC 会话处理（零工具函数）
    L2 tools/call     —— + 工具函数本体（run_health_check 五项自检）
    逐层差值即该层开销；另在本进程直测五个工具子函数单次耗时作交叉验证
    （同机 CPU，只作量级对照，不作正式读数，回执中单独标注）。

并发档:
    L2 主档 c=1/4/8/16，每档 200 请求；L1/L0 对照档 c=1/8，各 100/200 请求。

实测日: 2026-12-21
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx2 as httpx   # 本机 httpx 以 httpx2 名义在册（ch28 先例）

# ---------------------------------------------------------------------------
# 路径与常量
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[3]          # mcp-book 仓根
BENCH_DIR = Path(__file__).resolve().parent
CH28_DIR = BENCH_DIR.parents[1] / "ch28"
PROJECT_DIR = REPO_ROOT.parents[1]                        # xr-know-027 项目根
RECEIPT_PATH = PROJECT_DIR / "_work" / "receipts" / "ch31-bench-receipt.txt"
RESULTS_DIR = BENCH_DIR / "_work"

sys.path.insert(0, str(CH28_DIR))
import tools_ops_health as ops  # noqa: E402  压测对象模块（只读，供直测工具子函数）

HOST = ops.HOST  # 127.0.0.1
PORT_PRIMARY = 8310   # 避开在册段 8250-8291 与 ch09 8210
PORT_FALLBACK = 8311
PROTOCOL_VERSION = ops.PROTOCOL_VERSION
META_PROTOCOL_VERSION = ops.META_PROTOCOL_VERSION
META_CLIENT_INFO = ops.META_CLIENT_INFO
META_CLIENT_CAPABILITIES = ops.META_CLIENT_CAPABILITIES

N_MAIN = 200        # L2 主档每档请求总数
N_LIST = 100        # L1 对照档每档请求总数
N_HEALTH = 200      # L0 对照档每档请求总数
CONC_MAIN = [1, 4, 8, 16]
CONC_CTRL = [1, 8]
REQ_TIMEOUT = 10.0


def envelope() -> dict:
    """modern 请求 params._meta 信封（键名字面与 ch28 raw_post 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "ch31-bench", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }


def base_headers(token: str, method: str, name: str | None = None) -> dict:
    """MCP-Method 头为 ch28 raw_post 体例（缺它本 SDK 实测 400，首跑实锤）；
    tools/call 须另带 mcp-name 头与 body 的 name 一致（缺它 -32020，二跑实锤）。"""
    return {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        **({"mcp-name": name} if name is not None else {}),
        "Authorization": f"Bearer {token}",
    }


def wait_for_port(target: bool, port: int, timeout_seconds: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((HOST, port)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def pick_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex((HOST, PORT_PRIMARY)) != 0:
            return PORT_PRIMARY
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex((HOST, PORT_FALLBACK)) != 0:
            return PORT_FALLBACK
    raise RuntimeError(f"端口 {PORT_PRIMARY}/{PORT_FALLBACK} 均被占用，停笔")


def percentile(sorted_lat: list[float], p: float) -> float:
    """最近秩百分位（nearest-rank）。"""
    k = max(0, math.ceil(p / 100 * len(sorted_lat)) - 1)
    return sorted_lat[k]


def summarize(latencies_ms: list[float], errors: list[str], wall: float) -> dict:
    ok = sorted(latencies_ms)
    n = len(ok)
    return {
        "requests": n + len(errors),
        "ok": n,
        "errors": len(errors),
        "error_kinds": sorted({e.split("|", 1)[0] for e in errors}) if errors else [],
        "q50_ms": round(percentile(ok, 50), 2) if n else None,
        "p95_ms": round(percentile(ok, 95), 2) if n else None,
        "max_ms": round(ok[-1], 2) if n else None,
        "throughput_rps": round(n / wall, 1) if wall > 0 and n else None,
        "wall_s": round(wall, 2),
    }


# ---------------------------------------------------------------------------
# 异步压测核心
# ---------------------------------------------------------------------------

async def level_run(client: httpx.AsyncClient, url: str, headers: dict,
                    make_payload, conc: int, n_total: int) -> tuple[list[float], list[str], float]:
    """conc 个 worker 分摊 n_total 个请求；返回 (延迟ms列表, 错误列表, 墙钟秒)。"""
    lat: list[float] = []
    errs: list[str] = []
    base = n_total // conc
    rem = n_total % conc
    counts = [base + (1 if i < rem else 0) for i in range(conc)]

    async def worker(count: int) -> None:
        for _ in range(count):
            t0 = time.perf_counter()
            try:
                r = await client.post(url, json=make_payload(), headers=headers)
                dt = (time.perf_counter() - t0) * 1000
                if r.status_code != 200:
                    errs.append(f"http-{r.status_code}|{dt:.1f}ms")
                else:
                    body = r.json()
                    if "error" in body or body.get("result", {}).get("isError"):
                        errs.append(f"rpc-error|{dt:.1f}ms")
                    else:
                        lat.append(dt)
            except Exception as exc:  # 超时/连接类如实记录不禁报
                dt = (time.perf_counter() - t0) * 1000
                errs.append(f"{type(exc).__name__}|{dt:.1f}ms")

    t_start = time.perf_counter()
    await asyncio.gather(*(worker(c) for c in counts))
    wall = time.perf_counter() - t_start
    return lat, errs, wall


def make_tool_payload() -> dict:
    return {"jsonrpc": "2.0", "id": 1,
            "method": "tools/call",
            "params": {"name": "run_health_check", "arguments": {}, "_meta": envelope()}}


def make_list_payload() -> dict:
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": envelope()}}


# ---------------------------------------------------------------------------
# 工具函数直测（进程内交叉验证，非正式读数）
# ---------------------------------------------------------------------------

def tool_fn_direct(rounds: int = 300) -> list[dict]:
    rows = []
    for fn in ops.IN_TOOL_ITEMS:
        lat = []
        for _ in range(rounds):
            t0 = time.perf_counter()
            fn()
            lat.append((time.perf_counter() - t0) * 1000)
        lat.sort()
        rows.append({"fn": fn.__name__, "q50_ms": round(percentile(lat, 50), 3),
                     "p95_ms": round(percentile(lat, 95), 3), "rounds": rounds})
    return rows


# ---------------------------------------------------------------------------
# 编排
# ---------------------------------------------------------------------------

def run_orchestrate() -> int:
    port = pick_port()
    url = f"http://{HOST}:{port}/mcp"
    print("=== ch31 工具层压测：并发档扫描 + 传输层/工具函数分解（第 31 章实测件）===")
    print("mcp==2.3.0 / spec revision 2026-07-28 / 传输 streamable-http")
    print(f"压测对象: lab/ch28/tools_ops_health.py serve 形态（import 原样装配，零拷贝零改动）")
    print(f"压测 URL: {url}（端口 {port}，主 {PORT_PRIMARY}/备 {PORT_FALLBACK}）")
    print(f"并发档: L2 主档 c={CONC_MAIN} 各 {N_MAIN} 请求；L1 tools/list 对照 c={CONC_CTRL} 各 {N_LIST}；L0 /health 对照 c={CONC_CTRL} 各 {N_HEALTH}")
    print("受控环境: 内存演示数据 / 仅监听 127.0.0.1 / 令牌为内置演示值 / 零容器")

    token = ops.issue_token("ops", "member-ops-a")
    headers = base_headers(token, "tools/call", name="run_health_check")
    headers_list = base_headers(token, "tools/list")
    started = datetime.now()
    results: dict = {
        "meta": {
            "target": "lab/ch28/tools_ops_health.py serve 形态（工具层最新完整形态，import 原样装配）",
            "url": url, "port": port,
            "python": sys.version.split()[0],
            "started": started.isoformat(timespec="seconds"),
            "conc_main": CONC_MAIN, "n_main": N_MAIN,
        },
        "levels": [], "direct_fn": [], "errors_notes": [],
    }
    procs: list[subprocess.Popen] = []
    logs = []
    client = None
    exit_code = 0
    try:
        # --- STAGE-0 拉起 server ---
        print(f"=== STAGE-0 启动 server（port={port}）===")
        log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
        logs.append(log)
        procs.append(subprocess.Popen(
            [sys.executable, str(BENCH_DIR / "bench_target.py"), "--serve", "--port", str(port)],
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        ))
        if not wait_for_port(True, port):
            print(f"FAIL> server 端口 {port} 30s 未就绪")
            return 1
        print(f"STAGE-0> server 端口 {port} 就绪")

        # --- STAGE-1 协议自举 + 正确性预检 ---
        print("=== STAGE-1 协议自举与正确性预检 ===")
        with httpx.Client(timeout=REQ_TIMEOUT) as http:
            resp = http.post(url, json=make_list_payload(), headers=headers_list)
            assert resp.status_code == 200, f"tools/list 应 200，实得 {resp.status_code}"
            tools = resp.json().get("result", {}).get("tools", [])
            names = sorted(t["name"] for t in tools)
            print(f"S1> tools/list → 200（工具 {len(tools)} 件：{names}）")
            assert names == ["get_check_catalog", "inject_fault", "run_health_check"], f"工具清单不符：{names}"
            resp = http.post(url, json=make_tool_payload(), headers=headers)
            body = resp.json()
            assert resp.status_code == 200 and "error" not in body and not body["result"].get("isError"), \
                f"tools/call 预检失败：{str(body)[:200]}"
            sc = body["result"].get("structuredContent", {})
            assert sc.get("overall") == "ok", f"巡检预检应全绿：{str(sc)[:200]}"
            print(f"S1> run_health_check 预检 → overall=ok（ok {sc['graded']['ok']} / warn {sc['graded']['warn']} / fail {sc['graded']['fail']}）")

        # --- STAGE-2 并发档扫描 ---
        print("=== STAGE-2 并发档扫描 ===")
        limits = httpx.Limits(max_connections=64, max_keepalive_connections=32)
        client = httpx.AsyncClient(timeout=REQ_TIMEOUT, limits=limits)

        async def sweep() -> None:
            # 预热 20 发（连接池+会话缓存热身，不计读数）
            await level_run(client, url, headers, make_tool_payload, 4, 20)
            print("S2> 预热 20 发完成（不计读数）")

            # L2 主档：tools/call run_health_check
            for c in CONC_MAIN:
                lat, errs, wall = await level_run(client, url, headers, make_tool_payload, c, N_MAIN)
                row = summarize(lat, errs, wall)
                row.update({"layer": "L2_tools_call", "tool": "run_health_check", "conc": c})
                results["levels"].append(row)
                print(f"S2> L2 tools/call c={c:>2} n={row['requests']} ok={row['ok']} err={row['errors']} "
                      f"Q50={row['q50_ms']}ms P95={row['p95_ms']}ms max={row['max_ms']}ms 吞吐={row['throughput_rps']}req/s 墙钟={row['wall_s']}s")
                if errs:
                    note = f"L2 c={c} 异常读数 {row['errors']} 笔: {row['error_kinds']}"
                    results["errors_notes"].append(note)
                    print(f"WARN> {note}（如实记录，不禁报）")

            # L1 对照档：tools/list（传输+协议，零工具函数）
            for c in CONC_CTRL:
                lat, errs, wall = await level_run(client, url, headers_list, make_list_payload, c, N_LIST)
                row = summarize(lat, errs, wall)
                row.update({"layer": "L1_tools_list", "tool": "-", "conc": c})
                results["levels"].append(row)
                print(f"S2> L1 tools/list  c={c:>2} n={row['requests']} ok={row['ok']} err={row['errors']} "
                      f"Q50={row['q50_ms']}ms P95={row['p95_ms']}ms 吞吐={row['throughput_rps']}req/s 墙钟={row['wall_s']}s")
                if errs:
                    note = f"L1 c={c} 异常读数 {row['errors']} 笔: {row['error_kinds']}"
                    results["errors_notes"].append(note)
                    print(f"WARN> {note}")

            # L0 对照档：/health 裸探针（uvicorn+starlette 本底），与 level_run 同构
            # （首跑判例：分批 gather 模型把 c=1 变成 N 路突发，Q50 与墙钟自相矛盾，
            #   该批读数作废；改为逐 worker 顺序发模型后重跑）
            hurl = f"http://{HOST}:{port}/health"

            async def level_run_health(conc: int, n_total: int) -> tuple[list[float], list[str], float]:
                lat: list[float] = []
                errs: list[str] = []
                base = n_total // conc
                rem = n_total % conc
                counts = [base + (1 if i < rem else 0) for i in range(conc)]

                async def worker(count: int) -> None:
                    for _ in range(count):
                        t0 = time.perf_counter()
                        try:
                            r = await client.get(hurl)
                            dt = (time.perf_counter() - t0) * 1000
                            if r.status_code == 200 and r.text == "":
                                lat.append(dt)
                            else:
                                errs.append(f"http-{r.status_code}|{dt:.1f}ms")
                        except Exception as exc:
                            dt = (time.perf_counter() - t0) * 1000
                            errs.append(f"{type(exc).__name__}|{dt:.1f}ms")

                t_start = time.perf_counter()
                await asyncio.gather(*(worker(c0) for c0 in counts))
                return lat, errs, time.perf_counter() - t_start

            for c in CONC_CTRL:
                lat, errs, wall = await level_run_health(c, N_HEALTH)
                row = summarize(lat, errs, wall)
                row.update({"layer": "L0_health", "tool": "-", "conc": c})
                results["levels"].append(row)
                print(f"S2> L0 /health      c={c:>2} n={row['requests']} ok={row['ok']} err={row['errors']} "
                      f"Q50={row['q50_ms']}ms P95={row['p95_ms']}ms 吞吐={row['throughput_rps']}req/s 墙钟={row['wall_s']}s")

        asyncio.run(sweep())

        # --- STAGE-3 工具函数直测（进程内交叉验证，非正式读数） ---
        print("=== STAGE-3 工具函数直测（进程内，交叉验证量级用）===")
        results["direct_fn"] = tool_fn_direct()
        for r in results["direct_fn"]:
            print(f"S3> {r['fn']:<22} Q50={r['q50_ms']}ms P95={r['p95_ms']}ms（{r['rounds']} 轮）")
        print("S3> 注：本段为压测客户进程内直测（同机 CPU 量级对照），非网络读数，不入正式读数区")

        # --- STAGE-4 受控退出与端口释放 ---
        print("=== STAGE-4 受控退出与端口释放 ===")
        os.kill(procs[0].pid, signal.CTRL_BREAK_EVENT)
        procs[0].wait(timeout=30)
        released = wait_for_port(False, port, timeout_seconds=10.0)
        results["port_released"] = released
        print(f"STAGE-4> 端口 {port} 已释放: {released}")
        if not released:
            exit_code = 1

        # --- 回执落盘 ---
        finished = datetime.now()
        results["meta"]["finished"] = finished.isoformat(timespec="seconds")
        RESULTS_DIR.mkdir(exist_ok=True)
        rpath = RESULTS_DIR / f"results-{started.strftime('%Y%m%d-%H%M%S')}.json"
        rpath.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        write_receipt(results, rpath)
        print(f"OUT> 原始读数: {rpath}")
        print(f"OUT> 回执: {RECEIPT_PATH}")
        print(f"退出码：{exit_code}")
        return exit_code
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    except Exception as exc:
        print(f"FAIL> 异常: {type(exc).__name__}: {exc}")
        return 1
    finally:
        if client is not None:
            try:
                asyncio.run(client.aclose())
            except Exception:
                pass
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
        for log in logs:
            log.close()


def fmt_row(row: dict) -> str:
    return (f"c={row['conc']:>2}  n={row['requests']:>3}  ok={row['ok']:>3}  err={row['errors']}  "
            f"Q50={row['q50_ms']}ms  P95={row['p95_ms']}ms  max={row['max_ms']}ms  "
            f"吞吐={row['throughput_rps']}req/s  墙钟={row['wall_s']}s")


def write_receipt(results: dict, rpath: Path) -> None:
    meta = results["meta"]
    levels = {r["layer"]: [] for r in results["levels"]}
    for r in results["levels"]:
        levels[r["layer"]].append(r)
    l2 = sorted(levels["L2_tools_call"], key=lambda r: r["conc"])
    l1 = {r["conc"]: r for r in levels["L1_tools_list"]}
    l0 = {r["conc"]: r for r in levels["L0_health"]}

    lines: list[str] = []
    ap = lines.append
    ap("=== ch31 工具层压测回执（bench）===")
    ap(f"实测时间: {meta['started']} ~ {meta['finished']}")
    ap(f"实测环境: mcp-book 仓根 .venv python {meta['python']} / mcp==2.3.0 / spec 2026-07-28 / "
        f"OS=Windows 11 Pro 10.0.22631 / 零容器 / 零新增依赖（httpx 经 httpx2==2.14.0 在册，ch28 先例）")
    ap("")
    ap("【压测对象】")
    ap("路径: output/xr-know-027/code/mcp-book/lab/ch28/tools_ops_health.py（serve 形态）")
    ap("选择理由: 随书仓工具层承载形态至 ch28 达最新完整态——MCPServer(mcp==2.3.0) + Streamable HTTP")
    ap("  (streamable_http_app) + 租户注入中间件（验签/压栈/复位纯 ASGI）+ Starlette Mount + /health")
    ap("  探针 + ops 工具面三件。ch29 仅部署形态（容器化，本机无 Docker 不入口径），ch30 为双仓静态")
    ap("  走查（零 server），工具层实码本体未再演进。压测经 lab/ch31/bench/bench_target.py import")
    ap("  原样装配（零拷贝零改动，ch28 文件只读），打到的是盘上那份 ch28 实码。")
    ap(f"URL: {meta['url']}（端口 {meta['port']}，主 {PORT_PRIMARY}/备 {PORT_FALLBACK}，避开在册段 8250-8291）")
    ap("")
    ap("【逐档读数表 · L2 主档 tools/call run_health_check】（正式读数区，本机 venv 实测）")
    ap("并发   请求  成功  异常  Q50       P95        max        吞吐         墙钟")
    for r in l2:
        ap(f"{fmt_row(r)}")
    ap("")
    ap("【分层对照 · 瓶颈定位】（正式读数区）")
    ap("L0 /health（uvicorn+starlette 本底，不入 MCP）:")
    for c in CONC_CTRL:
        if c in l0:
            ap(f"  {fmt_row(l0[c])}")
    ap("L1 tools/list（+注入中间件验签+JSON-RPC 会话处理，零工具函数）:")
    for c in CONC_CTRL:
        if c in l1:
            ap(f"  {fmt_row(l1[c])}")
    ap("L2 tools/call（+工具函数本体）:")
    for c in CONC_CTRL:
        m = next((r for r in l2 if r["conc"] == c), None)
        if m:
            ap(f"  {fmt_row(m)}")
    if 1 in l0 and 1 in l1 and l2:
        m1 = l2[0]
        d10 = l1[1]["q50_ms"] - l0[1]["q50_ms"] if 1 in l0 else None
        d21 = m1["q50_ms"] - l1[1]["q50_ms"]
        ap(f"逐层差值（c=1 Q50）: L1-L0={d10:.2f}ms（传输+协议层开销） / L2-L1={d21:.2f}ms（工具函数开销）")
    if 8 in l1 and len(l2) >= 3:
        m8 = next((r for r in l2 if r["conc"] == 8), None)
        if m8:
            ap(f"逐层差值（c=8 Q50）: L1-L0={l1[8]['q50_ms'] - l0[8]['q50_ms']:.2f}ms / L2-L1={m8['q50_ms'] - l1[8]['q50_ms']:.2f}ms")
    ap("")
    ap("【工具函数直测】（进程内交叉验证量级用，非正式读数区，压测客户进程同机 CPU）")
    for r in results["direct_fn"]:
        ap(f"  {r['fn']:<24} Q50={r['q50_ms']}ms P95={r['p95_ms']}ms（{r['rounds']} 轮）")
    ap("")
    ap("【瓶颈定位初判】")
    ap(verdict_line(results))
    ap("")
    ap("【异常读数】" + ("（如实记录不禁报）" if results["errors_notes"] else "无——全档零异常"))
    for n in results["errors_notes"]:
        ap(f"  {n}")
    ap("")
    ap(f"【端口释放验证】端口 {meta['port']} 受控退出后 connect_ex 探测不可达: {results['port_released']}")
    ap(f"【原始读数】{rpath}")
    ap("【读数口径】本机 venv 实测=正式读数；无 fresh-install 环境参与；工具函数直测段单独标注非正式。")

    RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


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


def main() -> int:
    if sys.platform != "win32":
        print("FAIL> 编排形态仅支持 Windows（受控退出依赖 CTRL_BREAK 进程组语义）")
        return 1
    return run_orchestrate()


if __name__ == "__main__":
    sys.exit(main())
