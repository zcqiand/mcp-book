"""运维自检 tools 实验：平台健康自检与报错分级对照实测（第 28 章实装件）。

域实码锚（冻结仓 saas-identity-platform-fastapi v0.1.9-20261102，
commit 8ed1a6e15312ab81a3384ccf1b574f8f5219006f，只读）：
    src/saas_identity_platform_fastapi/app.py——家族健康探针 /health
    （L137-141）：@app.get("/health", include_in_schema=False)，匿名 200
    纯探针、无 body、不泄运行面信息；本章 lab server 的 /health 路由
    逐字镜像该语义（Response(status_code=200)，无 body）。

对照位（单 server，ops 面，沿 ch25/ch26/ch27 实装件骨架复用）：
    :8280 ops ——run_health_check()：运维值班员一句话巡检，五项自检项
                 逐项执行并按 ok/warn/fail 分级汇总（运维面角色判定，
                 最小权限回指 ch14：巡检面只授 ops 角色）；
                get_check_catalog()：自检项清单与分级口径申报；
                inject_fault(fault)：受控故障注入（教学演示面），
                 audit_wipe=清空审计台账（预期 warn）、
                 projection_leak=投影白名单混入敏感字段（预期 fail）、
                 restore=复原全部演示态。

编排形态一次跑完四段：
    STAGE-1 正常态巡检：协议自举 tools/list 200 + /health 匿名 200 +
      ops 令牌巡检全绿（ok 7 / warn 0 / fail 0）+ clerk 令牌被拒
      （运维面角色判定，读数不在册不演示）；
    STAGE-2 故障态对照：audit_wipe → 审计项 warn、overall=warn；
      projection_leak → 投影项 fail、overall=fail（分级驱动）；
    STAGE-3 复原复检：restore → 全绿复原，巡检可重复、分级可复原；
    STAGE-4 受控退出并验证端口释放。

两种运行形态（在 mcp-book 仓根）：
    <python> lab/ch28/tools_ops_health.py --serve --port N   # 服务形态
    <python> lab/ch28/tools_ops_health.py                    # 编排形态

受控环境声明：
    1. 演示数据为内存结构（字典与列表），进程退出即失，非真实经营数据；
    2. 仅监听 127.0.0.1，无外部可达面；
    3. 无真实库无真实凭据——JWT 密钥与全部演示令牌均为本文件内置演示值；
    4. 读数不对应真实数据，行内容为演示字面；
    5. 教学演示，非攻击教程。

SDK 判例（沿 ch27 口径）：工具层异常消息面不透传给调用方，isError 文本
仅泛化错误（2026-12-18 实测）——拒绝读数一律结构化 denied+reason 返回。
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import httpx2 as httpx
import jwt
import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.types import ASGIApp, Receive, Scope, Send

logging.getLogger("mcp").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

HOST = "127.0.0.1"
PORT_OPS = 8280   # 避开 ch25 8250/8251、ch26 8260/8261、ch27 8270/8271
URL_OPS = f"http://{HOST}:{PORT_OPS}/mcp"

PROTOCOL_VERSION = "2026-07-28"

META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"


# ---------------------------------------------------------------------------
# 注入层域件：逐字对齐冻结仓 impl/context.py 骨架（沿 ch25/ch26/ch27 实装件）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RequestContext:
    """单请求租户上下文（frozen，与冻结仓 RequestContext 同为不可变值对象）。"""

    tenant_key: str
    client_id: str


_CTX: ContextVar[RequestContext | None] = ContextVar("tenant_request_ctx", default=None)


def set_context(ctx: RequestContext) -> Any:
    """压栈当前请求上下文，返回 Token 交调用方 finally 复位（对齐 impl/context.py）。"""
    return _CTX.set(ctx)


def reset_context(token: Any) -> None:
    """复位到压栈前状态（对齐 impl/context.py reset_context）。"""
    _CTX.reset(token)


def get_context() -> RequestContext:
    """取当前请求上下文；缺失即 RuntimeError（对齐 impl/context.py 口径）。"""
    ctx = _CTX.get()
    if ctx is None:
        raise RuntimeError("租户上下文缺失——组合根中间件未装配，拒绝服务")
    return ctx


class TenantInjectionMiddleware:
    """HTTP 边缘注入租户上下文：验令牌 → set_context → 放行 → finally 复位。

    拒绝读数分两态：无令牌/坏令牌在本层直接 401（token 校验面），请求
    根本到不了工具层；令牌合法后的角色判断全部在工具层（授权面）。
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope.get("path") == "/health":
            # 基建端点不入功能树（冻结仓 app.py 先例）：匿名探针不过注入层，
            # 否则 401 会把纯探针挡在边缘——镜像冻结语义必须在装配位处理
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers") or []}
        claims = decode_demo_token(headers.get(b"authorization", b"").decode("latin-1"))
        if claims is None:
            response = JSONResponse(
                {"error": {"code": "UNAUTHORIZED", "message": "令牌缺失、坏签或过期"}},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        ctx = RequestContext(tenant_key=claims["tenant_key"], client_id=str(claims.get("sub", "")))
        token = set_context(ctx)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_context(token)


async def health_endpoint(request: object) -> Response:
    """健康探针：匿名 200 纯探针、无 body——逐字镜像冻结仓 app.py /health 语义
    （L137-141 @app.get("/health", include_in_schema=False)，不泄运行面信息）。"""
    return Response(status_code=200)


# ---------------------------------------------------------------------------
# 演示令牌（全部为内置演示值，见受控环境声明）
# ---------------------------------------------------------------------------

DEMO_ISSUER = "ops-health-demo"
# 演示密钥仍为内置演示值；长度取 44 字节以避开 pyjwt HMAC <32 字节告警（RFC 7518 §3.2）
DEMO_JWT_SECRET = "demo-secret-do-not-use-in-prod-0123456789abcdefgh"


def issue_token(tenant_key: str, actor_id: str, *, expires_in: int = 3600) -> str:
    """签发 HS256 演示令牌：sub=成员标识（actor），tenant_key=租户归属（演示值）。"""
    now = int(time.time())
    claims = {
        "iss": DEMO_ISSUER,
        "aud": DEMO_ISSUER,
        "sub": actor_id,
        "tenant_key": tenant_key,
        "iat": now,
        "exp": now + expires_in,
    }
    return jwt.encode(claims, DEMO_JWT_SECRET, algorithm="HS256")


def decode_demo_token(header_value: str) -> dict | None:
    """验签 + 过期校验；任何 InvalidTokenError 一律返回 None（上层落 401）。"""
    if not header_value.startswith("Bearer "):
        return None
    try:
        return jwt.decode(
            header_value[len("Bearer ") :].strip(),
            DEMO_JWT_SECRET,
            algorithms=["HS256"],
            audience=DEMO_ISSUER,
            issuer=DEMO_ISSUER,
        )
    except jwt.InvalidTokenError:
        return None


# ---------------------------------------------------------------------------
# 演示数据（内存字典，进程退出即失；字面沿 ch26/ch27 演示世界延续）
# ---------------------------------------------------------------------------

# 运维值班员台账（平台面，ops 角色承载巡检权限——最小权限回指 ch14）
DEMO_OPS = {
    "member-ops-a": {"display_name": "值班员A", "roles": ["ops"], "is_owner": False},
}

# 成员台账（巡检对象：沿 ch26/ch27 演示世界，tenant_a 2 成员 / tenant_b 1 成员）
DEMO_MEMBERS = {
    "tenant_a": {
        "member-owner-a": {"display_name": "甲租户属主", "roles": ["tenant_admin"], "is_owner": True},
        "member-clerk-a": {"display_name": "甲租户办事员", "roles": ["clerk"], "is_owner": False},
    },
    "tenant_b": {
        "member-owner-b": {"display_name": "乙租户属主", "roles": ["tenant_admin"], "is_owner": True},
    },
}

# 用户台账（巡检对象：状态字段取值必须落在 {0, 1}）
DEMO_USERS = {
    "tenant_a": [
        {"id": "SU-A-001", "username": "alice_a", "email": "alice@tenant-a.demo", "status": 1, "password_hash": "demo-hash-a1"},
        {"id": "SU-A-002", "username": "bob_a", "email": "bob@tenant-a.demo", "status": 0, "password_hash": "demo-hash-a2"},
    ],
    "tenant_b": [
        {"id": "SU-B-001", "username": "carol_b", "email": "carol@tenant-b.demo", "status": 1, "password_hash": "demo-hash-b1"},
    ],
}

# 审计台账（巡检对象：预置 ch27 收官态 3 条，seq 1-3 连续；拒绝也留痕口径延续）
AUDIT_LOG: list[dict[str, Any]] = [
    {"seq": 1, "ts": "2026-12-18T10:00:01", "actor": "member-owner-a", "tenant": "tenant_a",
     "action": "change_user_status", "target": "SU-A-002", "before": 1, "after": 0,
     "decision": "allowed", "reason": "-"},
    {"seq": 2, "ts": "2026-12-18T10:00:02", "actor": "member-clerk-a", "tenant": "tenant_a",
     "action": "change_user_status", "target": "SU-A-001", "before": None, "after": None,
     "decision": "denied", "reason": "role-not-authorized"},
    {"seq": 3, "ts": "2026-12-18T10:00:03", "actor": "member-owner-b", "tenant": "tenant_b",
     "action": "change_user_status", "target": "SU-A-001", "before": None, "after": None,
     "decision": "denied", "reason": "target-not-in-tenant-ledger"},
]

# 投影白名单（巡检对象：敏感字段禁入白名单，ch26 投影面口径延续）
USER_SAFE_FIELDS = ["id", "username", "email", "status"]

# 故障注入的复原快照（restore 用；内存演示态，进程退出即失）
_SNAPSHOT = {"audit_len": len(AUDIT_LOG), "safe_fields": list(USER_SAFE_FIELDS)}


def _ops_member(ctx: RequestContext) -> dict | None:
    return DEMO_OPS.get(ctx.client_id)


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


def _build_server() -> MCPServer:
    """装配 ops 面 MCPServer：巡检工具 + 自检项清单 + 受控故障注入。"""
    server = MCPServer(name="lab-ops-health", instructions="运维自检 tools 实验（受控演示数据，教学用）")

    @server.tool()
    def get_check_catalog() -> list[dict[str, Any]]:
        """自检项清单与分级口径申报：七项（工具面 5 + 编排面 2）逐项对冻结锚。"""
        catalog = [
            {"item": "protocol_gate", "face": "编排面", "check": "MCP 端点自举 tools/list 可达",
             "grading": "fail：端点不可达", "anchor": "saas app.py create_app 装配面"},
            {"item": "health_probe", "face": "编排面", "check": "/health 匿名 200 纯探针、无 body",
             "grading": "fail：探针非 200 或带 body", "anchor": "saas app.py /health L137-141"},
        ]
        for fn in IN_TOOL_ITEMS:
            catalog.append({"item": fn.__name__.replace("_run_item_", ""), "face": "工具面",
                            "check": (fn.__doc__ or "").split("：", 1)[-1].split("（")[0],
                            "grading": "fail：核心断言破" if fn not in (_run_item_audit,) else "warn：非核心异常",
                            "anchor": "见 run_health_check 读数"})
        return catalog

    @server.tool()
    def run_health_check() -> dict[str, Any]:
        """一句话巡检：五项自检项逐项执行，按 ok/warn/fail 分级汇总（受控演示数据）。

        Returns:
            overall: ok / warn / fail（fail > warn > ok 就低不就高）
            items: 逐项 {item, status, detail, anchor}
        """
        ctx = get_context()
        member = _ops_member(ctx)
        if member is None or "ops" not in member["roles"]:
            # 运维面角色判定：最小权限（ch14 定义位）——巡检面只授 ops 角色，
            # 拒绝读数结构化返回（SDK 异常不透传，沿 ch27 口径）
            return {"denied": True, "reason": "role-not-authorized",
                    "detail": f"{ctx.client_id} 无 ops 角色，巡检面拒绝"}
        items = [fn() for fn in IN_TOOL_ITEMS]
        graded = {s: sum(1 for it in items if it["status"] == s) for s in ("ok", "warn", "fail")}
        overall = "fail" if graded["fail"] else ("warn" if graded["warn"] else "ok")
        return {"overall": overall, "graded": graded, "items": items, "actor": ctx.client_id}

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

    return server


# 复原快照的深拷贝基底（模块级预留，restore 用）
_PRESET_AUDIT = [
    {"seq": 1, "ts": "2026-12-18T10:00:01", "actor": "member-owner-a", "tenant": "tenant_a",
     "action": "change_user_status", "target": "SU-A-002", "before": 1, "after": 0,
     "decision": "allowed", "reason": "-"},
    {"seq": 2, "ts": "2026-12-18T10:00:02", "actor": "member-clerk-a", "tenant": "tenant_a",
     "action": "change_user_status", "target": "SU-A-001", "before": None, "after": None,
     "decision": "denied", "reason": "role-not-authorized"},
    {"seq": 3, "ts": "2026-12-18T10:00:03", "actor": "member-owner-b", "tenant": "tenant_b",
     "action": "change_user_status", "target": "SU-A-001", "before": None, "after": None,
     "decision": "denied", "reason": "target-not-in-tenant-ledger"},
]


# ---------------------------------------------------------------------------
# 服务形态：把 MCP 应用包进注入层后交给 uvicorn（Mount 兜底判例沿 ch25）
# ---------------------------------------------------------------------------


def run_serve(port: int) -> None:
    """服务形态：阻塞常驻，直到编排形态发来退出信号。"""
    server = _build_server()
    mcp_asgi = server.streamable_http_app()
    session_manager = server._lowlevel_server._session_manager
    app = Starlette(
        routes=[
            Route("/health", health_endpoint),
            Mount("/", app=mcp_asgi),
        ],
        middleware=[Middleware(TenantInjectionMiddleware)],
        lifespan=lambda _app: session_manager.run(),
    )
    uvicorn.run(app, host=HOST, port=port, log_level="warning")


# ---------------------------------------------------------------------------
# 编排形态：裸探针（2026-07-28 modern 路径，沿 ch11-ch14 口径）
# ---------------------------------------------------------------------------


def wait_for_port(target: bool, port: int, timeout_seconds: float = 30.0) -> bool:
    """轮询 TCP 端口到期望状态；编排形态与 server 分属进程，阻塞轮询安全。"""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((HOST, port)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def envelope() -> dict:
    """构造 modern 请求的 params._meta 信封（键名字面与 SDK _make_modern_stamp 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "raw-probe", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }


def raw_post(url: str, method: str, params: dict, *, name: str | None = None, token: str | None = None) -> httpx.Response:
    """发一发 2026-07-28 口径的裸 JSON-RPC 请求；鉴权读数必须在 HTTP 层看。"""
    with httpx.Client(timeout=10.0) as http:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "MCP-Method": method,
            **({"mcp-name": name} if name is not None else {}),
            **({"Authorization": f"Bearer {token}"} if token is not None else {}),
        }
        return http.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)


def probe_tool(label: str, name: str, arguments: dict, token: str) -> tuple[str, object]:
    """裸探针 tools/call，按形态分派：(http, 读数) / (rpc, error) /
    (tool_error, 文本) / (ok, structuredContent)。"""
    resp = raw_post(URL_OPS, "tools/call", {"name": name, "arguments": arguments, "_meta": envelope()}, name=name, token=token)
    if resp.status_code != 200:
        print(f"{label}> HTTP 层拒绝：状态码={resp.status_code}")
        return ("http", resp.status_code)
    body = resp.json()
    if "error" in body:
        print(f"{label}> 协议层错误：{body['error']}")
        return ("rpc", body["error"])
    result = body.get("result", {})
    if result.get("isError"):
        text = result["content"][0]["text"]
        print(f"{label}> 工具层错误：{text[:200]}")
        return ("tool_error", text)
    return ("ok", result.get("structuredContent"))


def probe_health(label: str) -> None:
    """/health 匿名探针读数：200 无 body（镜像冻结仓 app.py /health 语义）。"""
    with httpx.Client(timeout=10.0) as http:
        resp = http.get(f"http://{HOST}:{PORT_OPS}/health")
    assert resp.status_code == 200 and resp.text == "", f"/health 应 200 无 body，实得 {resp.status_code} body={resp.text[:60]!r}"
    print(f"{label}> /health 匿名探针 → 200 无 body（镜像冻结仓 app.py /health 语义）")


def print_header() -> None:
    print("=== 运维自检 tools 实验：平台健康自检与报错分级（第 28 章实装件）===")
    print("mcp==2.3.0 / spec revision 2026-07-28 / 传输 streamable-http")
    print("ops server:", URL_OPS)
    print("受控环境：内存演示数据 / 仅监听 127.0.0.1 / 令牌与密钥均为内置演示值")
    print("域实码锚：冻结仓 v0.1.9-20261102 app.py /health（匿名 200 纯探针）")
    print("分级口径：自检项 ok/warn/fail 三档，overall 就低不就高")


def stage1_normal(token_ops: str, token_clerk: str) -> None:
    """STAGE-1：正常态巡检——协议自举 + 健康探针 + 全绿巡检 + 角色面拒绝。"""
    print("=== STAGE-1 正常态巡检（全量 7 项）===")
    resp = raw_post(URL_OPS, "tools/list", {"_meta": envelope()}, token=token_ops)
    assert resp.status_code == 200, f"tools/list 应 200，实得 {resp.status_code}"
    tools = resp.json().get("result", {}).get("tools", [])
    names = sorted(t["name"] for t in tools)
    print(f"H0> 协议自举 tools/list → 200（工具 {len(tools)} 件：{names}）")
    assert names == ["get_check_catalog", "inject_fault", "run_health_check"], f"工具清单不符：{names}"
    probe_health("H0")
    kind, sc = probe_tool("H1", "run_health_check", {}, token_ops)
    assert kind == "ok", f"巡检应成功，实得 {kind}"
    out = sc if isinstance(sc, dict) else {}
    items = out.get("items", [])
    graded = out.get("graded", {})
    print(f"H1> 正常态巡检 → overall={out.get('overall')}（ok {graded.get('ok')} / warn {graded.get('warn')} / fail {graded.get('fail')}，工具面 5 项）")
    for it in items:
        print(f"H1> [{it['status']}] {it['item']} {it['detail']}")
    assert out.get("overall") == "ok" and graded == {"ok": 5, "warn": 0, "fail": 0}, f"正常态应全绿，实得 {out}"
    print("H1> 全量 7 项汇总：ok 7 / warn 0 / fail 0（工具面 5 + 编排面 2）")
    kind, sc = probe_tool("H1", "run_health_check", {}, token_clerk)
    assert kind == "ok", f"clerk 巡检应得结构化拒绝，实得 {kind}"
    out = sc if isinstance(sc, dict) else {}
    assert out.get("denied") is True and out.get("reason") == "role-not-authorized", f"角色面拒绝读数不符：{out}"
    print("H1> clerk_a 巡检被拒：role-not-authorized（运维面只授 ops 角色，最小权限回指 ch14）")
    print("PASS> 正常态巡检成立：全绿巡检 + 健康探针 + 角色面拒绝三读数同框")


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


def stage3_restore(token_ops: str) -> None:
    """STAGE-3：复原复检——分级可复原、巡检可重复。"""
    print("=== STAGE-3 复原复检 ===")
    kind, sc = probe_tool("H3", "inject_fault", {"fault": "restore"}, token_ops)
    assert kind == "ok" and (sc or {}).get("restored") is True, f"复原应成功：{sc}"
    print("H3> 注入 restore：演示态复原")
    kind, sc = probe_tool("H3", "run_health_check", {}, token_ops)
    out = sc if isinstance(sc, dict) else {}
    graded = out.get("graded", {})
    print(f"H3> 复原巡检 → overall={out.get('overall')}（ok {graded.get('ok')} / warn {graded.get('warn')} / fail {graded.get('fail')}）")
    assert out.get("overall") == "ok" and graded == {"ok": 5, "warn": 0, "fail": 0}, f"复原后应全绿：{out}"
    print("PASS> 复原复检成立：分级可复原、巡检可重复")


def stage4_shutdown(proc: subprocess.Popen) -> int:
    """STAGE-4：受控退出并验证端口释放（server 进程退出码不锁数值）。"""
    print("=== STAGE-4 受控退出 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    proc.wait(timeout=30)
    released = wait_for_port(False, PORT_OPS, timeout_seconds=10.0)
    print(f"STAGE-4> 端口 8280 已释放: {released}")
    if not released:
        return 1
    print("PASS> 正常态巡检 / 故障态对照 / 复原复检 / 受控退出 全部通过")
    return 0


def run_orchestrate() -> int:
    """编排形态：回执头部 → server 拉起 → 四段实验 → 受控退出。"""
    print_header()
    token_ops = issue_token("ops", "member-ops-a")
    token_clerk = issue_token("tenant_a", "member-clerk-a")
    print("STAGE-0> 演示令牌已签发：member-ops-a（ops 平台面）+ member-clerk-a（tenant_a），HS256 演示密钥")
    print("=== STAGE-0 启动 server（ops=8280）===")
    logs = []
    procs: list[subprocess.Popen] = []
    try:
        log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
        logs.append(log)
        procs.append(
            subprocess.Popen(
                [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(PORT_OPS)],
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        )
        if not wait_for_port(True, PORT_OPS):
            print("FAIL> ops server 端口 8280 30s 未就绪")
            return 1
        print("STAGE-0> ops server 端口 8280 就绪")
        stage1_normal(token_ops, token_clerk)
        stage2_faults(token_ops)
        stage3_restore(token_ops)
        rc = stage4_shutdown(procs[0])
        print(f"退出码：{rc}")   # 收尾对账行：退出码落进回执正文，供正文对账锚引用（ch21/ch22 先例）
        return rc
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
        for log in logs:
            log.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="第 28 章 运维自检 tools 实验（健康自检与报错分级）")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻运行")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    if args.serve:
        run_serve(args.port if args.port is not None else PORT_OPS)
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate()


if __name__ == "__main__":
    sys.exit(main())
