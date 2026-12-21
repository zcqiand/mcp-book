"""多租户上下文注入实验：组合根中间件压栈/复位与越权堵漏的完整实测（第 25 章实装件）。

域实码锚（冻结仓 saas-identity-platform-fastapi v0.1.9-20261102，快照
chapters/_work/verify-ch024/saas-tag，只读）：
    impl/context.py 41 行——RequestContext frozen dataclass、
    _CTX: ContextVar(..., default=None)、set_context 返回 Token /
    reset_context 复位 / get_context 缺失即 RuntimeError；
    app.py L143-155——@app.middleware("http") set_context → call_next →
    finally reset_context(token) 的压栈/复位骨架。
本实验件沿用该骨架（上下文字段换成租户两件 tenant_key / client_id），
中间件以纯 ASGI 形式包住 MCP 入口，工具层只读 ContextVar。

对照位（vuln / fixed 双 server，沿 ch14 改造前/改造后对照体例）：
    两台都装配同一注入中间件（STAGE-4a 双 401 可证），差别在工具面——
    :8250 vuln  ——工具 naive_list_records(tenant_id) 自报租户参数、
                  不读注入上下文，跨租户读数混行（立危读数）；
    :8251 fixed ——工具 list_records()/whoami() 只读注入上下文，无租户
                  参数，跨租户再攻无入口（堵漏读数）。

两种运行形态（在 mcp-book 仓根）：
    <python> lab/ch25/tenant_context_server.py --serve --mode vuln|fixed --port N
    <python> lab/ch25/tenant_context_server.py            # 编排形态：跑完整实验

编排形态一次跑完五段：
    STAGE-1 立危：tenant_a 令牌在 vuln server 调 naive_list_records
      (tenant_id="tenant_b") → 返回 tenant_b 全部演示行（混行实锤）；
    STAGE-2 堵漏：同一令牌在 fixed server 调 list_records() → 仅
      tenant_a 行；whoami() 读数 tenant_key=tenant_a（上下文由中间件注入）；
      tools/list 核对 list_records 输入面零租户参数；
    STAGE-3 再攻被拒：同一令牌带伪造参数 tenant_id="tenant_b" 调
      list_records → 接口面无视该参数（输入 schema 无此槽位，SDK 丢弃
      域外实参），读数恒为本租户行，零 tenant_b 数据；
    STAGE-4 双态分立与逐请求隔离：无令牌/坏令牌 → 401（token 校验面）；
      tenant_b 令牌 → 仅 tenant_b 行（越权=过滤面，与 401 分立）；同一
      HTTP 连接先后两令牌 whoami 读数不串（Token finally 复位实测）；
    STAGE-5 受控退出并验证双端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

运行环境（批内验证环境，实测 2026-12-17）：
    本仓 .venv/Scripts/python.exe（python 3.10.11）
    mcp==2.3.0 / spec revision 2026-07-28（v2 线 API，导入路径
    mcp.server.mcpserver）；pyjwt（HS256 演示令牌）
    传输 streamable-http，端口 8250/8251（避开 ch9-ch22 既有 8210-8230）

受控环境声明：
    1. 演示数据为内存字典，进程退出即失，非真实经营数据；
    2. 仅监听 127.0.0.1，无外部可达面；
    3. 无真实库无真实凭据——JWT 密钥与全部演示令牌均为本文件内置演示值；
    4. 读数不对应真实数据，行内容为演示字面；
    5. 教学演示，非攻击教程。

实测回执：
    output/xr-know-027/_work/receipts/ch25-injection-run.txt（本文件实验）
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

# 本仓 venv 以 httpx2（httpx 改名包，2.14.0）承担 HTTP 客户端，接口同 httpx；
# 每条请求打一行 INFO 日志，与实验读数混排会把回执打花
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
PORT_VULN = 8250   # 避开 ch9-ch22 既有实验件 8210-8230
PORT_FIXED = 8251
URL_VULN = f"http://{HOST}:{PORT_VULN}/mcp"
URL_FIXED = f"http://{HOST}:{PORT_FIXED}/mcp"

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# _meta 信封键名（ch11-ch14 实测口径）：裸探针必须带齐信封才能走到工具层
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# ---------------------------------------------------------------------------
# 注入层域件：逐字对齐冻结仓 impl/context.py 的骨架（字段面换成租户两件）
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
# 演示令牌与演示数据（全部为内置演示值，见受控环境声明）
# ---------------------------------------------------------------------------

DEMO_ISSUER = "tenant-context-demo"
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


DEMO_RECORDS: dict[str, list[dict[str, str]]] = {
    "tenant_a": [
        {"id": "TR-A-001", "item": "演示样品甲-1", "tenant_key": "tenant_a"},
        {"id": "TR-A-002", "item": "演示样品甲-2", "tenant_key": "tenant_a"},
    ],
    "tenant_b": [
        {"id": "TR-B-001", "item": "演示样品乙-1", "tenant_key": "tenant_b"},
        {"id": "TR-B-002", "item": "演示样品乙-2", "tenant_key": "tenant_b"},
    ],
}


# ---------------------------------------------------------------------------
# 组合根注入层：纯 ASGI 中间件，压栈/复位骨架对齐冻结仓 app.py L143-155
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
    """按形态装配 MCPServer：vuln=改造前教学面（工具自报租户，不读上下文）；fixed=堵漏面（工具只读注入上下文）。"""
    server = MCPServer(name="lab-tenant-context", instructions="多租户上下文注入实验（受控演示数据，教学用）")

    if mode == "vuln":

        @server.tool()
        def naive_list_records(tenant_id: str) -> list[dict[str, str]]:
            """【改造前教学面】按调用方自报的租户参数取记录（受控演示数据）。

            Args:
                tenant_id: 调用方自报的租户标识（不做任何校验——这正是漏洞本体）
            """
            return list(DEMO_RECORDS.get(tenant_id, []))

        return server

    @server.tool()
    def list_records() -> list[dict[str, str]]:
        """取当前调用方所属租户的记录——租户身份只读组合根注入的上下文，工具不设租户参数（受控演示数据）。"""
        ctx = get_context()
        return list(DEMO_RECORDS.get(ctx.tenant_key, []))

    @server.tool()
    def whoami() -> dict[str, str]:
        """回显当前请求注入的租户上下文，供逐请求隔离实测（受控演示数据）。"""
        ctx = get_context()
        return {"tenant_key": ctx.tenant_key, "client_id": ctx.client_id}

    return server


# ---------------------------------------------------------------------------
# 服务形态：把 MCP 应用包进注入层后交给 uvicorn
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
    # 包住的是整个外层 app（含 mount），注入层才能拦住全部到工具层的路径；
    # 只把中间件写进 middleware 列表而不挂 MCP 子应用，会得到 404（首跑判例）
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
    """发一发 2026-07-28 口径的裸 JSON-RPC 请求；鉴权读数必须在 HTTP 层看。

    tools/call 属 name-bearing 方法：mcp-name 头须与报文 name 逐字一致
    （ch11/ch12 实测口径），否则 -32020 会混进越权读数里。
    """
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
    """STAGE-1 立危：改造前工具按自报参数读数，跨租户混行实锤。"""
    print("=== STAGE-1 立危：vuln server（工具面自报租户，不读注入上下文）===")
    kind, sc = probe_tool("S1", URL_VULN, "naive_list_records", {"tenant_id": "tenant_b"}, token_a)
    assert kind == "ok", f"改造前 tools/call 应成功，实得 {kind}"
    rows = rows_of(sc)
    ids = sorted(row["id"] for row in rows)
    print("S1> tenant_a 令牌调 naive_list_records(tenant_id=tenant_b) → 返回", len(rows), "行：", ids)
    assert ids == ["TR-B-001", "TR-B-002"], "改造前应读到 tenant_b 全部演示行（混行实锤）"
    print("PASS> 立危读数成立：参数面自报租户即读他租户行")


def stage2_fixed(token_a: str) -> None:
    """STAGE-2 堵漏面：注入层装配后，工具只读上下文，输入面零租户参数。"""
    print("=== STAGE-2 堵漏面：fixed server（工具面只读注入上下文）===")
    kind, sc = probe_tool("S2", URL_FIXED, "list_records", {}, token_a)
    assert kind == "ok", f"堵漏面 tools/call 应成功，实得 {kind}"
    rows = rows_of(sc)
    ids = sorted(row["id"] for row in rows)
    print("S2> tenant_a 令牌调 list_records() → 返回", len(rows), "行：", ids)
    assert ids == ["TR-A-001", "TR-A-002"], "堵漏面应只返回 tenant_a 自己的行"
    kind, sc = probe_tool("S2", URL_FIXED, "whoami", {}, token_a)
    assert kind == "ok", f"whoami 应成功，实得 {kind}"
    who = sc if isinstance(sc, dict) else {}
    print("S2> whoami() →", who)
    assert who.get("tenant_key") == "tenant_a" and who.get("client_id") == "demo-client-a", "上下文应由中间件注入"
    schemas = list_tools_schema("S2", URL_FIXED, token_a)
    props = schemas.get("list_records", {}).get("properties", {})
    print("S2> tools/list：list_records 输入面 properties =", props)
    assert not props and "tenant_id" not in props, "堵漏面输入面不得有租户参数"
    print("PASS> 堵漏读数成立：租户身份来自注入上下文，接口面无指名租户入口")


def stage3_reattack(token_a: str) -> None:
    """STAGE-3 再攻被拒：伪造 tenant_id 参数打堵漏面，读数必须恒为本租户行。

    实态（首跑实测）：输入 schema 面无 tenant_id 槽位，SDK 直接无视域外
    实参——拒绝表现为「参数无效 + 按注入上下文过滤」，两种形态都算被拒。
    """
    print("=== STAGE-3 再攻被拒：同一令牌带伪造参数打堵漏面 ===")
    kind, sc = probe_tool("S3", URL_FIXED, "list_records", {"tenant_id": "tenant_b"}, token_a)
    print("S3> list_records(tenant_id=tenant_b) → 分派形态:", kind)
    if kind == "ok":
        ids = sorted(row["id"] for row in rows_of(sc))
        print("S3> 伪造参数下返回行：", ids)
        assert ids == ["TR-A-001", "TR-A-002"], "伪造参数不得改变过滤读数：应仍只返回 tenant_a 行"
    else:
        assert "TR-B" not in str(sc), "拒绝读数里不得混入 tenant_b 行"
    print("PASS> 再攻被拒：租户指名入口已封死——伪造参数被接口面无视，读数恒为本租户行")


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
    # 4c tenant_b 令牌 → 仅 tenant_b 行（越权=过滤面，与 401 分立）
    kind, sc = probe_tool("S4c", URL_FIXED, "list_records", {}, token_b)
    assert kind == "ok", f"tenant_b 合法令牌应成功，实得 {kind}"
    ids = sorted(row["id"] for row in rows_of(sc))
    print("S4c> tenant_b 令牌调 list_records() → 返回", len(ids), "行：", ids)
    assert ids == ["TR-B-001", "TR-B-002"], "越权面读数应是按上下文过滤，而非 401"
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
    print("STAGE-5> 端口 8250 已释放:", released_v, " / 端口 8251 已释放:", released_f)
    if not (released_v and released_f):
        return 1
    print("PASS> 立危 / 堵漏 / 再攻被拒 / 双态分立+隔离 / 受控退出 全部通过")
    return 0


def print_header() -> None:
    print("=== 多租户上下文注入实验（第 25 章实装件）===")
    print("mcp==2.3.0 / spec revision 2026-07-28 / 传输 streamable-http")
    print("vuln server:", URL_VULN, " / fixed server:", URL_FIXED)
    print("受控环境：内存演示数据 / 仅监听 127.0.0.1 / 令牌与密钥均为内置演示值")


def run_orchestrate() -> int:
    """编排形态：回执头部 → 双 server 拉起 → 五段实验 → 受控退出。"""
    print_header()
    token_a = issue_token("tenant_a", "demo-client-a")
    token_b = issue_token("tenant_b", "demo-client-b")
    print("STAGE-0> 演示令牌已签发：tenant_a（demo-client-a）/ tenant_b（demo-client-b），HS256 演示密钥")
    print("=== STAGE-0 启动双 server（vuln=8250 / fixed=8251）===")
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
    parser = argparse.ArgumentParser(description="第 25 章 多租户上下文注入实验")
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

