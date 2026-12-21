"""身份查询 tools 实验：三类查询工具在租户隔离下的泄漏对照与字段暴露面实测（第 26 章实装件）。

域实码锚（冻结仓 saas-identity-platform-fastapi v0.1.9-20261102，
commit 8ed1a6e15312ab81a3384ccf1b574f8f5219006f，只读）：
    src/saas_identity_platform_fastapi/entities.py——身份域实体字段面
    （sys_user / tenant / tenant_application / oauth_client / oauth_access_token
    / tenant_member），演示数据字段逐项镜像该冻结口径（sqlacodegen 反推件）。
租户上下文骨架沿用第 25 章实装件（lab/ch25/tenant_context_server.py）：
    注入中间件压栈/复位、工具层只读 ContextVar、两态分立（401 vs 过滤）。

对照位（vuln / fixed 双 server，沿 ch14/ch25 改造前/改造后对照体例）：
    :8260 vuln  ——naive_query_users(tenant_id) 自报租户参数 + 整行返回
                  （含 password_hash 等敏感字段），泄漏两维实锤：跨租户行
                  混行 + 敏感字段外泄；
    :8261 fixed ——query_users() / query_applications() / query_tokens()
                  三类查询工具只读注入上下文 + 安全字段投影白名单，
                  跨租户与敏感字段两维同时封死。

两种运行形态（在 mcp-book 仓根）：
    <python> lab/ch26/identity_query_server.py --serve --mode vuln|fixed --port N
    <python> lab/ch26/identity_query_server.py            # 编排形态：跑完整实验

编排形态一次跑完五段：
    STAGE-1 立危：tenant_a 令牌调 naive_query_users(tenant_id="tenant_b")
      → 返回 tenant_b 用户行且行内含 password_hash（跨租户混行 + 敏感
      字段外泄，两维泄漏同框）；
    STAGE-2 堵漏：同一令牌调三类 fixed 工具 → 仅本租户行 + 安全投影
      （password_hash / client_secret / access_token 三类敏感键零出现）；
      tools/list 核对三工具输入面零租户参数；
    STAGE-3 再攻被拒：同一令牌带伪造 tenant_id 参数逐个打三类工具 →
      接口面无视域外实参，读数恒为本租户行；
    STAGE-4 双态分立与逐请求隔离：无令牌/坏令牌 → 401；tenant_b 令牌
      三类工具读数仅 tenant_b；同一 HTTP 连接三连读 whoami 不串；
    STAGE-5 受控退出并验证双端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

运行环境（批内验证环境，实测 2026-12-18）：
    本仓 .venv/Scripts/python.exe（python 3.10.11）
    mcp==2.3.0 / spec revision 2026-07-28（v2 线 API，导入路径
    mcp.server.mcpserver）；pyjwt（HS256 演示令牌）
    传输 streamable-http，端口 8260/8261（避开 ch25 既有 8250/8251）

受控环境声明：
    1. 演示数据为内存字典，进程退出即失，非真实经营数据；
    2. 仅监听 127.0.0.1，无外部可达面；
    3. 无真实库无真实凭据——JWT 密钥与全部演示令牌均为本文件内置演示值；
    4. 读数不对应真实数据，行内容为演示字面；
    5. 教学演示，非攻击教程。

实测回执：
    output/xr-know-027/_work/receipts/ch26-identity-query-run.txt（本文件实验）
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

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文读数不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# 本仓 venv 以 httpx2（httpx 改名包，2.14.0）承担 HTTP 客户端，接口同 httpx
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpx2.httpcore").setLevel(logging.WARNING)

import httpx2 as httpx
import jwt
import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.types import ASGIApp, Receive, Scope, Send

HOST = "127.0.0.1"
PORT_VULN = 8260   # 避开 ch25 既有 8250/8251
PORT_FIXED = 8261
URL_VULN = f"http://{HOST}:{PORT_VULN}/mcp"
URL_FIXED = f"http://{HOST}:{PORT_FIXED}/mcp"

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# _meta 信封键名（ch11-ch14 实测口径）：裸探针必须带齐信封才能走到工具层
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# ---------------------------------------------------------------------------
# 注入层域件：逐字对齐冻结仓 impl/context.py 骨架（沿 ch25 实装件，字段面同两件）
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


# ---------------------------------------------------------------------------
# 演示令牌（全部为内置演示值，见受控环境声明）
# ---------------------------------------------------------------------------

DEMO_ISSUER = "identity-query-demo"
# 演示密钥仍为内置演示值；长度取 44 字节以避开 pyjwt HMAC <32 字节告警（RFC 7518 §3.2）
DEMO_JWT_SECRET = "demo-secret-do-not-use-in-prod-0123456789abcdefgh"


def issue_token(tenant_key: str, client_id: str, *, expires_in: int = 3600) -> str:
    """签发 HS256 演示令牌：sub=客户端标识，tenant_key=租户归属（演示值）。"""
    now = int(time.time())
    claims = {
        "iss": DEMO_ISSUER,
        "aud": DEMO_ISSUER,
        "sub": client_id,
        "tenant_key": tenant_key,
        "iat": now,
        "exp": now + expires_in,
    }
    return jwt.encode(claims, DEMO_JWT_SECRET, algorithm="HS256")


def decode_demo_token(header_value: str) -> dict | None:
    """从 Authorization 头验出 claims；缺失/坏签/过期/缺租户声明一律 None。"""
    if not header_value.lower().startswith("bearer "):
        return None
    token = header_value[7:].strip()
    try:
        claims = jwt.decode(
            token,
            DEMO_JWT_SECRET,
            algorithms=["HS256"],
            audience=DEMO_ISSUER,
            issuer=DEMO_ISSUER,
        )
    except jwt.InvalidTokenError:
        return None
    if not isinstance(claims.get("tenant_key"), str) or not claims["tenant_key"]:
        return None
    return claims


# ---------------------------------------------------------------------------
# 演示身份域数据：字段面镜像冻结仓 entities.py（sys_user / tenant_application
# + oauth_client / oauth_access_token 口径）；敏感字段为演示字面，仅用于
# 字段暴露面对照，非真实凭据
# ---------------------------------------------------------------------------

# 三类查询工具的安全投影白名单（字段暴露面）：
#   users       ← sys_user（剔除 password 域敏感字段）
#   applications← tenant_application + oauth_client（剔除 client_secret）
#   tokens      ← oauth_access_token（剔除 access_token 本体）
USER_SAFE_FIELDS = ("id", "username", "email", "mobile", "status", "failed_attempts")
APP_SAFE_FIELDS = ("client_id", "client_name", "status", "expire_time")
TOKEN_SAFE_FIELDS = ("token_id", "client_id", "token_type", "expires_at", "revoked")
SENSITIVE_FIELDS = ("password_hash", "client_secret", "access_token")

DEMO_IDENTITY: dict[str, dict[str, list[dict[str, Any]]]] = {
    "tenant_a": {
        "users": [
            {"id": "SU-A-001", "username": "alice_a", "email": "alice@tenant-a.demo",
             "mobile": "13800000001", "status": 1, "failed_attempts": 0,
             "password_hash": "demo-pw-hash-a-001"},
            {"id": "SU-A-002", "username": "bob_a", "email": "bob@tenant-a.demo",
             "mobile": "13800000002", "status": 1, "failed_attempts": 2,
             "password_hash": "demo-pw-hash-a-002"},
        ],
        "applications": [
            {"client_id": "app-a-001", "client_name": "考勤系统（租户甲）", "status": 1,
             "expire_time": "2027-06-30", "client_secret": "demo-secret-app-a-001"},
            {"client_id": "app-a-002", "client_name": "报销系统（租户甲）", "status": 1,
             "expire_time": "2027-03-31", "client_secret": "demo-secret-app-a-002"},
        ],
        "tokens": [
            {"token_id": "tok-a-001", "client_id": "app-a-001", "token_type": "Bearer",
             "expires_at": "2026-12-18T12:00:00", "revoked": False,
             "access_token": "demo-at-value-a-001"},
            {"token_id": "tok-a-002", "client_id": "app-a-002", "token_type": "Bearer",
             "expires_at": "2026-12-18T13:00:00", "revoked": True,
             "access_token": "demo-at-value-a-002"},
        ],
    },
    "tenant_b": {
        "users": [
            {"id": "SU-B-001", "username": "carol_b", "email": "carol@tenant-b.demo",
             "mobile": "13900000001", "status": 1, "failed_attempts": 0,
             "password_hash": "demo-pw-hash-b-001"},
            {"id": "SU-B-002", "username": "dave_b", "email": "dave@tenant-b.demo",
             "mobile": "13900000002", "status": 1, "failed_attempts": 1,
             "password_hash": "demo-pw-hash-b-002"},
        ],
        "applications": [
            {"client_id": "app-b-001", "client_name": "工单系统（租户乙）", "status": 1,
             "expire_time": "2027-09-30", "client_secret": "demo-secret-app-b-001"},
        ],
        "tokens": [
            {"token_id": "tok-b-001", "client_id": "app-b-001", "token_type": "Bearer",
             "expires_at": "2026-12-18T14:00:00", "revoked": False,
             "access_token": "demo-at-value-b-001"},
        ],
    },
}


def project(row: dict[str, Any], safe_fields: tuple[str, ...]) -> dict[str, Any]:
    """安全投影：只保留白名单字段（字段暴露面收在工具层一处）。"""
    return {key: row[key] for key in safe_fields if key in row}


# ---------------------------------------------------------------------------
# 组合根注入层：纯 ASGI 中间件（沿 ch25 实装件骨架）
# ---------------------------------------------------------------------------


class TenantInjectionMiddleware:
    """HTTP 边缘注入租户上下文：验令牌 → set_context → 放行 → finally 复位。

    拒绝读数分两态：无令牌/坏令牌在本层直接 401（token 校验面），请求
    根本到不了工具层；令牌合法但读他租户，则由工具层按注入上下文过滤
    （越权面）。两态在读数上分立。
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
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


async def health_endpoint(request: object) -> JSONResponse:
    """健康探针：回显形态与端口，供编排形态等待就绪。"""
    mode = getattr(health_endpoint, "mode", "?")
    return JSONResponse({"status": "ok", "mode": mode})


def build_server(mode: str) -> MCPServer:
    """按形态装配 MCPServer：vuln=改造前教学面（自报租户+整行返回）；fixed=堵漏面（上下文过滤+安全投影）。"""
    server = MCPServer(name="lab-identity-query", instructions="身份查询 tools 租户隔离实验（受控演示数据，教学用）")

    if mode == "vuln":

        @server.tool()
        def naive_query_users(tenant_id: str) -> list[dict[str, Any]]:
            """【改造前教学面】按调用方自报的租户参数取用户行，整行返回（受控演示数据）。

            Args:
                tenant_id: 调用方自报的租户标识（不做任何校验——这正是漏洞本体）
            """
            return list(DEMO_IDENTITY.get(tenant_id, {}).get("users", []))

        return server

    @server.tool()
    def query_users() -> list[dict[str, Any]]:
        """查当前租户的用户清单——租户身份只读注入上下文，输出按安全投影白名单（受控演示数据）。"""
        ctx = get_context()
        rows = DEMO_IDENTITY.get(ctx.tenant_key, {}).get("users", [])
        return [project(row, USER_SAFE_FIELDS) for row in rows]

    @server.tool()
    def query_applications() -> list[dict[str, Any]]:
        """查当前租户的应用接入清单——租户身份只读注入上下文，输出按安全投影白名单（受控演示数据）。"""
        ctx = get_context()
        rows = DEMO_IDENTITY.get(ctx.tenant_key, {}).get("applications", [])
        return [project(row, APP_SAFE_FIELDS) for row in rows]

    @server.tool()
    def query_tokens() -> list[dict[str, Any]]:
        """查当前租户的访问令牌台账——租户身份只读注入上下文，输出按安全投影白名单（受控演示数据）。"""
        ctx = get_context()
        rows = DEMO_IDENTITY.get(ctx.tenant_key, {}).get("tokens", [])
        return [project(row, TOKEN_SAFE_FIELDS) for row in rows]

    @server.tool()
    def whoami() -> dict[str, str]:
        """回显当前请求注入的租户上下文，供逐请求隔离实测（受控演示数据）。"""
        ctx = get_context()
        return {"tenant_key": ctx.tenant_key, "client_id": ctx.client_id}

    return server


# ---------------------------------------------------------------------------
# 服务形态：把 MCP 应用包进注入层后交给 uvicorn（Mount 兜底判例沿 ch25）
# ---------------------------------------------------------------------------


def run_serve(mode: str, port: int) -> None:
    """服务形态：阻塞常驻，直到编排形态发来退出信号。"""
    server = build_server(mode)
    # streamable_http_app() 装配后，会话管理器挂在 lowlevel server 上，
    # lifespan 必须由外层 Starlette 接管（对齐 SDK run() 的内部装配）
    mcp_asgi = server.streamable_http_app()
    session_manager = server._lowlevel_server._session_manager
    health_endpoint.mode = mode  # type: ignore[attr-defined]
    # 关键装配点：MCP 子应用以 Mount("/") 兜底挂进外层路由——外层 middleware
    # 包住的是整个外层 app（含 mount），注入层才能拦住全部到工具层的路径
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
        return post_with(http, url, method, params, name=name, token=token)


def post_with(http: httpx.Client, url: str, method: str, params: dict, *, name: str | None = None, token: str | None = None) -> httpx.Response:
    """raw_post 的复用形态：调用方可自带 httpx.Client（逐请求隔离实测要同一连接）。"""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        **({"mcp-name": name} if name is not None else {}),
        **({"Authorization": f"Bearer {token}"} if token is not None else {}),
    }
    return http.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)


def probe_tool(label: str, url: str, name: str, arguments: dict, token: str | None) -> tuple[str, object]:
    """裸探针 tools/call，按形态分派：(http, 读数) / (rpc, error) /
    (tool_error, 文本) / (ok, structuredContent)——三层拒绝对应三层读数。"""
    resp = raw_post(url, "tools/call", {"name": name, "arguments": arguments, "_meta": envelope()}, name=name, token=token)
    if resp.status_code != 200:
        print(f"{label}> HTTP 层拒绝：状态码={resp.status_code} body={resp.text[:120]}")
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


def rows_of(sc: object) -> list:
    """从 structuredContent 里取记录清单：list 直取，dict 型查 result 键。"""
    if isinstance(sc, list):
        return sc
    if isinstance(sc, dict) and "result" in sc:
        return sc["result"]
    return []


def list_tools_schema(label: str, url: str, token: str) -> dict:
    """裸探针 tools/list，返回 name → inputSchema 的映射。"""
    resp = raw_post(url, "tools/list", {"_meta": envelope()}, token=token)
    assert resp.status_code == 200, f"{label}> tools/list 状态码异常：{resp.status_code}"
    result = resp.json().get("result", {})
    sc = result.get("structuredContent") or result
    tools = sc.get("tools", []) if isinstance(sc, dict) else sc
    return {t["name"]: t.get("inputSchema", {}) for t in tools}


# ---------------------------------------------------------------------------
# 编排形态：五段实验主体
# ---------------------------------------------------------------------------


def stage1_breach(token_a: str) -> None:
    """STAGE-1 立危：改造前工具按自报参数读数，跨租户混行与敏感字段外泄两维同框。"""
    print("=== STAGE-1 立危：vuln server（工具面自报租户 + 整行返回）===")
    kind, sc = probe_tool("S1", URL_VULN, "naive_query_users", {"tenant_id": "tenant_b"}, token_a)
    assert kind == "ok", f"改造前 tools/call 应成功，实得 {kind}"
    rows = rows_of(sc)
    ids = sorted(row["id"] for row in rows)
    print("S1> tenant_a 令牌调 naive_query_users(tenant_id=tenant_b) → 返回", len(rows), "行：", ids)
    assert ids == ["SU-B-001", "SU-B-002"], "改造前应读到 tenant_b 全部用户行（混行实锤）"
    leaked = sorted({key for row in rows for key in row if key in SENSITIVE_FIELDS})
    print("S1> 行内敏感字段外泄：", leaked)
    assert "password_hash" in leaked, "改造前整行返回应外泄 password_hash（敏感字段维实锤）"
    print("PASS> 立危读数成立：跨租户混行与敏感字段外泄两维泄漏同框")


def stage2_fixed(token_a: str) -> None:
    """STAGE-2 堵漏面：三类查询工具上下文过滤 + 安全投影，输入面零租户参数。"""
    print("=== STAGE-2 堵漏面：fixed server（上下文过滤 + 安全投影白名单）===")
    expect = {
        "query_users": (["SU-A-001", "SU-A-002"], USER_SAFE_FIELDS),
        "query_applications": (["app-a-001", "app-a-002"], APP_SAFE_FIELDS),
        "query_tokens": (["tok-a-001", "tok-a-002"], TOKEN_SAFE_FIELDS),
    }
    for tool, (want_ids, safe_fields) in expect.items():
        kind, sc = probe_tool("S2", URL_FIXED, tool, {}, token_a)
        assert kind == "ok", f"{tool} 应成功，实得 {kind}"
        rows = rows_of(sc)
        key = "id" if tool == "query_users" else "client_id" if tool == "query_applications" else "token_id"
        ids = sorted(str(row.get(key)) for row in rows)
        print(f"S2> {tool}() → 返回", len(rows), "行：", ids)
        assert ids == want_ids, f"{tool} 应只返回本租户行，实得 {ids}"
        leaked = sorted({k for row in rows for k in row if k in SENSITIVE_FIELDS})
        assert not leaked, f"{tool} 安全投影不得外泄敏感字段，实得 {leaked}"
        offlist = sorted({k for row in rows for k in row if k not in safe_fields})
        assert not offlist, f"{tool} 输出字段应全在白名单内，实得 {offlist}"
    kind, sc = probe_tool("S2", URL_FIXED, "whoami", {}, token_a)
    assert kind == "ok", f"whoami 应成功，实得 {kind}"
    who = sc if isinstance(sc, dict) else {}
    print("S2> whoami() →", who)
    assert who.get("tenant_key") == "tenant_a" and who.get("client_id") == "demo-client-a", "上下文应由中间件注入"
    schemas = list_tools_schema("S2", URL_FIXED, token_a)
    for tool in expect:
        props = schemas.get(tool, {}).get("properties", {})
        print(f"S2> tools/list：{tool} 输入面 properties =", props)
        assert not props, f"{tool} 输入面不得有租户参数"
    print("PASS> 堵漏读数成立：本租户行 + 白名单投影 + 输入面零租户参数")


def stage3_reattack(token_a: str) -> None:
    """STAGE-3 再攻被拒：伪造 tenant_id 参数逐个打三类工具，读数恒为本租户行。

    实态（沿 ch25 首跑实测）：输入 schema 面无 tenant_id 槽位，SDK 直接
    无视域外实参——拒绝表现为「参数无效 + 按注入上下文过滤」。
    """
    print("=== STAGE-3 再攻被拒：同一令牌带伪造参数逐个打三类工具 ===")
    own_key = {"query_users": ("id", "SU-A"), "query_applications": ("client_id", "app-a"), "query_tokens": ("token_id", "tok-a")}
    for tool, (key, prefix) in own_key.items():
        kind, sc = probe_tool("S3", URL_FIXED, tool, {"tenant_id": "tenant_b"}, token_a)
        print(f"S3> {tool}(tenant_id=tenant_b) → 分派形态:", kind)
        assert kind == "ok", f"{tool} 伪造参数应被无视并正常分派，实得 {kind}"
        rows = rows_of(sc)
        assert rows, f"{tool} 读数不得为空"
        assert all(str(row.get(key, "")).startswith(prefix) for row in rows), \
            f"{tool} 伪造参数下读数应仍为本租户行（{prefix} 前缀）"
        assert "SU-B" not in str(sc) and "app-b" not in str(sc) and "tok-b" not in str(sc), \
            f"{tool} 拒绝读数里不得混入 tenant_b 数据"
    print("PASS> 再攻被拒：三类工具租户指名入口全部封死，读数恒为本租户行")


def stage4_states(token_a: str, token_b: str) -> None:
    """STAGE-4 双态分立与逐请求隔离：401 校验面 vs 越权过滤面，复位不串读。"""
    print("=== STAGE-4 双态分立与逐请求隔离 ===")
    # 4a 无令牌 → 401（两台 server 同口径，token 校验面）
    for label, url in (("S4a-vuln", URL_VULN), ("S4a-fixed", URL_FIXED)):
        resp = raw_post(url, "tools/list", {"_meta": envelope()})
        print(f"S4a> {label} 无令牌 tools/list → 状态码 {resp.status_code}")
        assert resp.status_code == 401, "无令牌请求应在注入层被 401 拒绝"
        assert "www-authenticate" in {k.lower() for k in resp.headers}, "401 应带 WWW-Authenticate 头"
    # 4b 坏令牌（篡改签名）→ 401
    tampered = token_a[:-3] + "xyz"
    resp = raw_post(URL_FIXED, "tools/list", {"_meta": envelope()}, token=tampered)
    print("S4b> 坏令牌（篡改签名）→ 状态码", resp.status_code)
    assert resp.status_code == 401, "坏签令牌应被验签拒为 401"
    # 4c tenant_b 令牌 → 三类工具读数仅 tenant_b（越权=过滤面，与 401 分立）
    b_key = {"query_users": ("id", ["SU-B-001", "SU-B-002"]),
             "query_applications": ("client_id", ["app-b-001"]),
             "query_tokens": ("token_id", ["tok-b-001"])}
    for tool, (key, want) in b_key.items():
        kind, sc = probe_tool("S4c", URL_FIXED, tool, {}, token_b)
        assert kind == "ok", f"tenant_b 合法令牌 {tool} 应成功，实得 {kind}"
        ids = sorted(str(row.get(key)) for row in rows_of(sc))
        print(f"S4c> tenant_b 令牌调 {tool}() → 返回", len(ids), "行：", ids)
        assert ids == want, f"越权面读数应是按上下文过滤：{tool} 应仅 tenant_b 行"
    # 4d 同一 HTTP 连接先后两令牌三连读，Token finally 复位不串
    seq: list[dict] = []
    with httpx.Client(timeout=10.0) as http:
        for tk in (token_a, token_b, token_a):
            resp = post_with(http, URL_FIXED, "tools/call", {"name": "whoami", "arguments": {}, "_meta": envelope()}, name="whoami", token=tk)
            body = resp.json()
            sc = body.get("result", {}).get("structuredContent", {})
            seq.append(sc if isinstance(sc, dict) else {})
    readings = [(s.get("tenant_key"), s.get("client_id")) for s in seq]
    print("S4d> 同一连接三连读 whoami →", readings)
    assert [s.get("tenant_key") for s in seq] == ["tenant_a", "tenant_b", "tenant_a"], "复位失效会串读：三连读应逐请求归位"
    print("PASS> 双态分立（401 vs 过滤）成立，逐请求隔离三连读无串")


def stage5_shutdown(procs: list[subprocess.Popen]) -> int:
    """STAGE-5：受控退出并验证双端口释放（server 进程退出码不锁数值）。"""
    print("=== STAGE-5 受控退出 ===")
    for proc in procs:
        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    for proc in procs:
        proc.wait(timeout=30)
    released_v = wait_for_port(False, PORT_VULN, timeout_seconds=10.0)
    released_f = wait_for_port(False, PORT_FIXED, timeout_seconds=10.0)
    print("STAGE-5> 端口 8260 已释放:", released_v, " / 端口 8261 已释放:", released_f)
    if not (released_v and released_f):
        return 1
    print("PASS> 立危 / 堵漏 / 再攻被拒 / 双态分立+隔离 / 受控退出 全部通过")
    return 0


def print_header() -> None:
    print("=== 身份查询 tools 实验（第 26 章实装件）===")
    print("mcp==2.3.0 / spec revision 2026-07-28 / 传输 streamable-http")
    print("vuln server:", URL_VULN, " / fixed server:", URL_FIXED)
    print("受控环境：内存演示数据 / 仅监听 127.0.0.1 / 令牌与密钥均为内置演示值")
    print("字段口径：演示数据镜像冻结仓 v0.1.9-20261102 entities.py 身份域字段面")


def run_orchestrate() -> int:
    """编排形态：回执头部 → 双 server 拉起 → 五段实验 → 受控退出。"""
    print_header()
    token_a = issue_token("tenant_a", "demo-client-a")
    token_b = issue_token("tenant_b", "demo-client-b")
    print("STAGE-0> 演示令牌已签发：tenant_a（demo-client-a）/ tenant_b（demo-client-b），HS256 演示密钥")
    print("=== STAGE-0 启动双 server（vuln=8260 / fixed=8261）===")
    procs: list[subprocess.Popen] = []
    logs = []
    try:
        for mode, port in (("vuln", PORT_VULN), ("fixed", PORT_FIXED)):
            log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
            logs.append(log)
            procs.append(
                subprocess.Popen(
                    [sys.executable, os.path.abspath(__file__), "--serve", "--mode", mode, "--port", str(port)],
                    stdout=log, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            )
        for proc, (mode, port) in zip(procs, (("vuln", PORT_VULN), ("fixed", PORT_FIXED))):
            if not wait_for_port(True, port):
                print(f"FAIL> {mode} server 端口 {port} 30s 未就绪")
                return 1
            print(f"STAGE-0> {mode} server 端口 {port} 就绪")
        stage1_breach(token_a)
        stage2_fixed(token_a)
        stage3_reattack(token_a)
        stage4_states(token_a, token_b)
        rc = stage5_shutdown(procs)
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
    parser = argparse.ArgumentParser(description="第 26 章 身份查询 tools 实验")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻运行")
    parser.add_argument("--mode", choices=["vuln", "fixed"], default=None, help="服务形态：vuln=改造前 / fixed=堵漏面")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    if args.serve:
        if args.mode is None:
            print("FAIL> 服务形态必须指定 --mode vuln|fixed")
            return 2
        run_serve(args.mode, args.port if args.port is not None else (PORT_VULN if args.mode == "vuln" else PORT_FIXED))
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate()


if __name__ == "__main__":
    sys.exit(main())
