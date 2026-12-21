#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ch32 多 server 组合实测：单进程客户端 + 双 server 并跑回执（第 32 章实装件）。

用途:
    同一客户端进程内建立两条独立 streamable-http 连接——
    连接 A 连 lab/ch26 身份查询 server（fixed 模式）调 query_users；
    连接 B 连 lab/ch28 工具运维健康 server 调 run_health_check。
    两条连接各自独立握手（tools/list 自举）、各自独立调用、各自计时，
    产出本章正文「双项目 server 组合运行」唯一事实源回执。
    全部读数为真实实测，禁预估。

启动方式（在 mcp-book 仓根，本文件自动拉起两 server 并受控收尾）:
    .venv/Scripts/python.exe lab/ch32/combo_client.py

端口约定:
    identity fixed → 8320（被占用则顺延 8322）
    tools_ops_health → 8321（被占用则顺延 8323）
    顺延事实写入回执；实际占用端口均经 connect_ex 实测后确定。

被组合对象（零拷贝零改动，子进程原样拉起盘上实码）:
    lab/ch26/identity_query_server.py --serve --mode fixed --port N
    lab/ch28/tools_ops_health.py --serve --port N

Output:
    回执   = output/xr-know-027/_work/receipts/ch32-combo-receipt.txt
    退出码 : 0=双连接建立+双工具调用成功+双端口释放；1=任一失败

运行环境（与 ch31 bench 同一冻结口径）:
    本仓 .venv（python 3.10.11 / mcp==2.3.0 / spec 2026-07-28），
    HTTP 客户端走 httpx2（httpx 改名包 2.14.0，ch28 先例），零新增依赖。
    连接构式沿 ch26 编排形态与 ch31 bench 的裸 JSON-RPC modern 口径
    （params._meta 信封 + MCP-Protocol-Version / MCP-Method 头）。

实测日: 2026-12-21
"""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import httpx2 as httpx   # 本机 httpx 以 httpx2 名义在册（ch28 先例）

# ---------------------------------------------------------------------------
# 路径与常量
# ---------------------------------------------------------------------------

CH32_DIR = Path(__file__).resolve().parent              # lab/ch32
LAB_DIR = CH32_DIR.parent                               # lab
REPO_ROOT = LAB_DIR.parent                              # mcp-book 仓根
PROJECT_DIR = REPO_ROOT.parents[1]                      # xr-know-027 项目根
RECEIPT_PATH = PROJECT_DIR / "_work" / "receipts" / "ch32-combo-receipt.txt"
CH26_SERVER = LAB_DIR / "ch26" / "identity_query_server.py"
CH28_SERVER = LAB_DIR / "ch28" / "tools_ops_health.py"

HOST = "127.0.0.1"
PORT_IDENTITY_PRIMARY = 8320      # 避开在册段 8250-8291 与 ch31 8310/8311
PORT_OPS_PRIMARY = 8321
PORT_IDENTITY_FALLBACK = 8322
PORT_OPS_FALLBACK = 8323

sys.path.insert(0, str(LAB_DIR / "ch26"))
sys.path.insert(0, str(LAB_DIR / "ch28"))
import identity_query_server as idq  # noqa: E402  只读复用其 issue_token/常量
import tools_ops_health as ops       # noqa: E402  只读复用其 issue_token/常量

PROTOCOL_VERSION = idq.PROTOCOL_VERSION       # 2026-07-28，与冻结口径一致
META_PROTOCOL_VERSION = idq.META_PROTOCOL_VERSION
META_CLIENT_INFO = idq.META_CLIENT_INFO
META_CLIENT_CAPABILITIES = idq.META_CLIENT_CAPABILITIES

REQ_TIMEOUT = 15.0


def envelope() -> dict:
    """modern 请求 params._meta 信封（键名字面与 ch26/ch31 raw_post 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "ch32-combo-client", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }


def port_free(port: int) -> bool:
    """connect_ex 实测端口空闲（==0 即被占用）。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, port)) != 0


def wait_for_port(target: bool, port: int, timeout_seconds: float = 30.0) -> bool:
    """轮询 TCP 端口到期望状态（沿 ch26/ch31 同名先例）。"""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if port_free(port) == (not target):
            return True
        time.sleep(0.3)
    return False


def post_rpc(http: httpx.Client, url: str, method: str, params: dict, *,
             name: str | None, token: str) -> tuple[float, httpx.Response]:
    """沿 ch31 bench 头构式发一发裸 JSON-RPC；返回 (耗时ms, 原样响应)。"""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        **({"mcp-name": name} if name is not None else {}),
        "Authorization": f"Bearer {token}",
    }
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": {**params, "_meta": envelope()}}
    t0 = time.perf_counter()
    resp = http.post(url, json=payload, headers=headers, timeout=REQ_TIMEOUT)
    return (time.perf_counter() - t0) * 1000.0, resp


def main() -> int:
    started = datetime.now()
    t_start = time.perf_counter()
    lines: list[str] = []
    notes: list[str] = []
    exit_code = 0
    procs: list[subprocess.Popen] = []
    logs = []

    def emit(text: str) -> None:
        print(text)
        lines.append(text)

    def fail(text: str) -> None:
        nonlocal exit_code
        exit_code = 1
        emit(f"FAIL> {text}")

    try:
        # --- STAGE-0 环境实查与端口占用实测 ---
        emit("=== ch32 多 server 组合实测回执（combo_client）===")
        from importlib.metadata import version
        import uvicorn as _uv
        emit(f"实测时间: {started.isoformat(timespec='seconds')}")
        emit(f"实测环境: python {sys.version.split()[0]} / mcp=={version('mcp')} / "
             f"spec {PROTOCOL_VERSION} / httpx2=={version('httpx2')} / uvicorn=={_uv.__version__} / "
             f"OS=Windows 11 Pro 10.0.22631 / 零容器 / 零新增依赖")
        emit(f"客户端: lab/ch32/combo_client.py（单进程双连接，构式沿 ch26 编排形态+ch31 bench）")
        emit("")

        port_id = PORT_IDENTITY_PRIMARY if port_free(PORT_IDENTITY_PRIMARY) else PORT_IDENTITY_FALLBACK
        port_ops = PORT_OPS_PRIMARY if port_free(PORT_OPS_PRIMARY) else PORT_OPS_FALLBACK
        if port_id == PORT_IDENTITY_PRIMARY:
            emit(f"端口实测: {PORT_IDENTITY_PRIMARY} 空闲 → identity fixed 用 {port_id}")
        else:
            notes.append(f"主端口 {PORT_IDENTITY_PRIMARY} 被占用，identity fixed 顺延至 {port_id}")
            emit(f"端口实测: {PORT_IDENTITY_PRIMARY} 被占用 → identity fixed 顺延 {port_id}")
        if port_ops == PORT_OPS_PRIMARY:
            emit(f"端口实测: {PORT_OPS_PRIMARY} 空闲 → tools_ops_health 用 {port_ops}")
        else:
            notes.append(f"主端口 {PORT_OPS_PRIMARY} 被占用，tools_ops_health 顺延至 {port_ops}")
            emit(f"端口实测: {PORT_OPS_PRIMARY} 被占用 → tools_ops_health 顺延 {port_ops}")
        url_id = f"http://{HOST}:{port_id}/mcp"
        url_ops = f"http://{HOST}:{port_ops}/mcp"
        emit("")

        # --- STAGE-1 拉起两 server（子进程原样跑盘上实码）---
        emit("=== STAGE-1 拉起两 server ===")
        for label, script, args in (
            ("identity-fixed", CH26_SERVER, ["--serve", "--mode", "fixed", "--port", str(port_id)]),
            ("tools-ops-health", CH28_SERVER, ["--serve", "--port", str(port_ops)]),
        ):
            log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
            logs.append(log)
            proc = subprocess.Popen(
                [sys.executable, str(script), *args],
                stdout=log, stderr=subprocess.STDOUT,
                cwd=str(REPO_ROOT),
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            procs.append(proc)
            emit(f"launch> {label}: pid={proc.pid} script={script.name} args={' '.join(args)}")
        ok_id = wait_for_port(True, port_id)
        ok_ops = wait_for_port(True, port_ops)
        emit(f"ready> identity fixed 端口 {port_id} 就绪: {ok_id}")
        emit(f"ready> tools_ops_health 端口 {port_ops} 就绪: {ok_ops}")
        if not ok_id:
            fail(f"identity fixed 端口 {port_id} 30s 未就绪")
        if not ok_ops:
            fail(f"tools_ops_health 端口 {port_ops} 30s 未就绪")
        emit("")

        if ok_id and ok_ops:
            # --- STAGE-2 双连接建立（两条独立 httpx2.Client，各自 tools/list 自举）---
            emit("=== STAGE-2 双连接建立（tools/list 自举）===")
            tok_id = idq.issue_token("tenant_a", "combo-client-a")
            tok_ops = ops.issue_token("platform", "member-ops-a")
            with httpx.Client(timeout=REQ_TIMEOUT) as conn_id, httpx.Client(timeout=REQ_TIMEOUT) as conn_ops:
                ms, resp = post_rpc(conn_id, url_id, "tools/list", {}, name=None, token=tok_id)
                id_tools = [t.get("name") for t in resp.json().get("result", {}).get("tools", [])] if resp.status_code == 200 else []
                emit(f"conn-A(identity fixed)> HTTP {resp.status_code} 耗时={ms:.1f}ms tools={id_tools}")
                conn_a_ok = resp.status_code == 200 and "query_users" in id_tools

                ms, resp = post_rpc(conn_ops, url_ops, "tools/list", {}, name=None, token=tok_ops)
                ops_tools = [t.get("name") for t in resp.json().get("result", {}).get("tools", [])] if resp.status_code == 200 else []
                emit(f"conn-B(tools_ops_health)> HTTP {resp.status_code} 耗时={ms:.1f}ms tools={ops_tools}")
                conn_b_ok = resp.status_code == 200 and "run_health_check" in ops_tools
                if not conn_a_ok:
                    fail("连接 A tools/list 自举未见到 query_users")
                if not conn_b_ok:
                    fail("连接 B tools/list 自举未见到 run_health_check")
                emit("")

                # --- STAGE-3 双工具调用（各自入参+原样返回+耗时）---
                emit("=== STAGE-3 双工具调用 ===")
                ms_a, resp_a = post_rpc(conn_id, url_id, "tools/call",
                                        {"name": "query_users", "arguments": {}},
                                        name="query_users", token=tok_id)
                body_a = resp_a.text
                ok_a = resp_a.status_code == 200 and '"isError": true' not in body_a and '"isError":true' not in body_a
                emit(f"conn-A> tools/call query_users arguments={{}} 耗时={ms_a:.1f}ms HTTP={resp_a.status_code}")
                emit(f"conn-A> 原样返回: {body_a}")

                ms_b, resp_b = post_rpc(conn_ops, url_ops, "tools/call",
                                        {"name": "run_health_check", "arguments": {}},
                                        name="run_health_check", token=tok_ops)
                body_b = resp_b.text
                ok_b = resp_b.status_code == 200 and '"isError": true' not in body_b and '"isError":true' not in body_b
                emit(f"conn-B> tools/call run_health_check arguments={{}} 耗时={ms_b:.1f}ms HTTP={resp_b.status_code}")
                emit(f"conn-B> 原样返回: {body_b}")
                if not ok_a:
                    fail("连接 A query_users 调用失败")
                if not ok_b:
                    fail("连接 B run_health_check 调用失败")
                emit("")

        # --- STAGE-4 受控退出与双端口释放 ---
        emit("=== STAGE-4 受控退出与双端口释放 ===")
        for proc, label, port in ((procs[0], "identity-fixed", port_id), (procs[1], "tools-ops-health", port_ops)):
            if proc.poll() is None:
                os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
            released = wait_for_port(False, port, timeout_seconds=10.0)
            emit(f"exit> {label} 退出码={proc.returncode} 端口 {port} 已释放: {released}")
            if not released:
                fail(f"{label} 端口 {port} 未释放")
    except Exception as exc:
        fail(f"异常: {type(exc).__name__}: {exc}")
    finally:
        for proc in procs:
            if proc.poll() is None:
                try:
                    proc.kill()
                    proc.wait(timeout=10)
                except Exception:
                    pass
        for log in logs:
            log.close()

    wall = time.perf_counter() - t_start
    emit("")
    emit(f"总运行时长: {wall:.2f}s（自 STAGE-0 起）")
    for n in notes:
        emit(f"备注: {n}")
    emit(f"退出码: {exit_code}")
    lines.append("")
    lines.append(f"【实测口径】读数全部为本机 venv 实跑实测（combo_client 单进程双连接），禁预估；"
                 f"被组合两 server 为子进程原样拉起盘上实码（零拷贝零改动）。")

    RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"OUT> 回执: {RECEIPT_PATH}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
