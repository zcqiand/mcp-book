"""变更类 tools 实验：写操作的授权边界与审计留痕对照实测（第 27 章实装件）。

域实码锚（冻结仓 saas-identity-platform-fastapi v0.1.9-20261102，
commit 8ed1a6e15312ab81a3384ccf1b574f8f5219006f，只读）：
    src/saas_identity_platform_fastapi/impl/security.py——verify_path_tenant
    （L113-124）：路径租户 ≠ JWT tenant_id → ForbiddenError 403，租户面
    断言是冻结仓写操作唯一的授权闸；require_bearer（L105-110）fail-fast
    取身份。
    src/saas_identity_platform_fastapi/impl/members_impl.py——写操作三连
    （update L277 / assign_roles L295 / change_status L330）全部只过
    verify_path_tenant 租户面，无任何角色级检查；is_owner 仅作 DTO 回显
    （L89 isOwner=member.is_owner），创建时硬编码 False（L153），从未
    参与权限判断。audit 词面在冻结仓 impl/ 全目录零命中——审计日志为
    本章定义位（glossary defined_at=27）。

对照位（vuln / fixed 双 server，沿 ch14/ch25/ch26 改造前/改造后体例）：
    :8270 vuln  ——change_user_status_naive(tenant_id, user_id, new_status)：
                  只做租户面断言（镜像 verify_path_tenant），调用者角色
                  不查、审计不留——租户内普通成员可停用管理员账号；
    :8271 fixed ——change_user_status(user_id, new_status)：调用者身份由
                  注入上下文解析，写前授权断言（is_owner / tenant_admin
                  角色面兑现），目标按上下文圈定台账查无即拒；写前后
                  对照与决策（放行/拒绝）全部落内存审计台账，拒绝也留痕。
                  拒绝读数为结构化 denied+reason（SDK 工具层异常不透传
                  消息面，isError 文本仅泛化错误，2026-12-18 实测），与
                  放行读数同构可对账。

两种运行形态（在 mcp-book 仓根）：
    <python> lab/ch27/tools_write.py --serve --mode vuln|fixed --port N
    <python> lab/ch27/tools_write.py            # 编排形态：跑完整实验

编排形态一次跑完五段：
    STAGE-1 立危：tenant_a 普通成员（member-clerk-a）令牌调
      change_user_status_naive 停用本租户管理员账号 SU-A-001 → 写操作
      落地（租户面校验通过、角色面敞开），随后 query_audit → 0 条
      （写操作全程零留痕）；
    STAGE-2 堵漏：owner_a 调 fixed 工具改 SU-A-002 → 放行且审计序号 1；
      clerk_a 改 SU-A-001 → 授权拒绝；query_audit → 2 条（1 放行 +
      1 拒绝）；写后 query_users 复核状态一处已变一处未被越权改动；
    STAGE-3 再攻被拒：clerk_a 再攻普通账号恒拒；owner_b 越租户目标
      拒（台账按上下文圈定查无此人）；vuln 面跨租户写仍被租户面挡外
      （租户面拒外、角色面对内敞开——对照读数）；
    STAGE-4 双态分立与审计对账：无令牌/坏令牌 → 401；全量审计条目
      字段面完整（ts/actor/action/target/before/after/decision），拒绝
      条目 after 全空（未发生的写不产出 after 读数）；vuln 面审计仍 0 条
      （改造前后留痕差距 = 4:0）；
    STAGE-5 受控退出并验证双端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

独立对账件：lab/ch27/audit_verify/verify_audit.py——读编排回执，
逐行核对审计对账关键读数（确定性文本断言，零 LLM）。

运行环境（批内验证环境，实测 2026-12-18）：
    本仓 .venv/Scripts/python.exe（python 3.10.11）
    mcp==2.3.0 / spec revision 2026-07-28（v2 线 API，导入路径
    mcp.server.mcpserver）；pyjwt（HS256 演示令牌）
    传输 streamable-http，端口 8270/8271（避开 ch25 8250/8251、
    ch26 8260/8261）

受控环境声明：
    1. 演示数据为内存字典，进程退出即失，非真实经营数据；
    2. 仅监听 127.0.0.1，无外部可达面；
    3. 无真实库无真实凭据——JWT 密钥与全部演示令牌均为本文件内置演示值；
    4. 读数不对应真实数据，行内容为演示字面；
    5. 教学演示，非攻击教程。

实测回执：
    output/xr-know-027/_work/receipts/ch27-audit-write-run.txt（本文件实验）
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
PORT_VULN = 8270   # 避开 ch25 8250/8251、ch26 8260/8261
PORT_FIXED = 8271
URL_VULN = f"http://{HOST}:{PORT_VULN}/mcp"
URL_FIXED = f"http://{HOST}:{PORT_FIXED}/mcp"

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# _meta 信封键名（ch11-ch14 实测口径）：裸探针必须带齐信封才能走到工具层
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# ---------------------------------------------------------------------------
# 注入层域件：逐字对齐冻结仓 impl/context.py 骨架（沿 ch25/ch26 实装件）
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

DEMO_ISSUER = "write-audit-demo"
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
# 演示身份域数据：成员台账镜像冻结仓 tenant_member + tenant_member_role 口径
# （is_owner 布尔 + roles 经绑定表展开）；用户台账镜像 entities.py sys_user
# 字段面，member_id 记 member↔user 归属（tenant_member.user_id 映射口径），
# 不在查询投影白名单内。敏感位无——本章靶面是授权与审计，非字段暴露。
# ---------------------------------------------------------------------------

# 角色面演示数据：冻结仓 is_owner 只回显不判权（members_impl.py L89/L153），
# 本章 fixed 面把它兑现成写前授权断言（属主权限差的演示锚）
DEMO_MEMBERS: dict[str, dict[str, Any]] = {
    "member-owner-a": {"tenant_key": "tenant_a", "display_name": "甲租户管理员",
                       "roles": ["tenant_admin"], "is_owner": True},
    "member-clerk-a": {"tenant_key": "tenant_a", "display_name": "甲租户办事员",
                       "roles": ["clerk"], "is_owner": False},
    "member-owner-b": {"tenant_key": "tenant_b", "display_name": "乙租户管理员",
                       "roles": ["tenant_admin"], "is_owner": True},
}

DEMO_USERS: dict[str, list[dict[str, Any]]] = {
    "tenant_a": [
        {"id": "SU-A-001", "username": "alice_a", "email": "alice@tenant-a.demo",
         "mobile": "13800000001", "status": 1, "failed_attempts": 0,
         "member_id": "member-owner-a"},
        {"id": "SU-A-002", "username": "bob_a", "email": "bob@tenant-a.demo",
         "mobile": "13800000002", "status": 1, "failed_attempts": 2,
         "member_id": "member-clerk-a"},
    ],
    "tenant_b": [
        {"id": "SU-B-001", "username": "carol_b", "email": "carol@tenant-b.demo",
         "mobile": "13900000001", "status": 1, "failed_attempts": 0,
         "member_id": "member-owner-b"},
        {"id": "SU-B-002", "username": "dave_b", "email": "dave@tenant-b.demo",
         "mobile": "13900000002", "status": 1, "failed_attempts": 1,
         "member_id": "member-clerk-b"},
    ],
}

USER_SAFE_FIELDS = ("id", "username", "email", "mobile", "status", "failed_attempts")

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


def project(row: dict[str, Any], safe_fields: tuple[str, ...]) -> dict[str, Any]:
    """安全投影：只保留白名单字段（沿 ch26 查询面体例）。"""
    return {key: row[key] for key in safe_fields if key in row}


# ---------------------------------------------------------------------------
# 组合根注入层：纯 ASGI 中间件（沿 ch25/ch26 实装件骨架）
# ---------------------------------------------------------------------------


class TenantInjectionMiddleware:
    """HTTP 边缘注入租户上下文：验令牌 → set_context → 放行 → finally 复位。

    拒绝读数分两态：无令牌/坏令牌在本层直接 401（token 校验面），请求
    根本到不了工具层；令牌合法后的授权判断全部在工具层（授权面），
    两态在读数上分立。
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
    """按形态装配 MCPServer：vuln=改造前教学面（租户面断言+零授权+零审计）；
    fixed=堵漏面（授权断言+审计台账+拒绝留痕）。"""
    server = MCPServer(name="lab-write-audit", instructions="变更类 tools 授权边界与审计留痕实验（受控演示数据，教学用）")

    if mode == "vuln":

        @server.tool()
        def change_user_status_naive(tenant_id: str, user_id: str, new_status: int) -> dict[str, Any]:
            """【改造前教学面】按自报租户参数改用户状态：只做租户面断言
            （镜像冻结仓 verify_path_tenant），调用者角色不查、审计不留
            （受控演示数据）。

            Args:
                tenant_id: 调用方自报的租户标识（仅与令牌租户比对——这是唯一闸门）
                user_id: 目标用户标识
                new_status: 目标状态（0=停用 / 1=启用）
            """
            ctx = get_context()
            if tenant_id != ctx.tenant_key:
                # 租户面拒绝读数：结构化 denied+reason（不抛异常——SDK 工具层
                # 异常文本不透传消息面，拒绝读数要与放行读数同构可对账）
                return {"denied": True, "reason": "tenant-mismatch",
                        "path": tenant_id, "jwt": ctx.tenant_key}
            row = next((u for u in DEMO_USERS.get(tenant_id, []) if u["id"] == user_id), None)
            if row is None:
                return {"denied": True, "reason": "user-not-found", "user_id": user_id}
            before = row["status"]
            row["status"] = new_status
            return {"user_id": user_id, "before": before, "after": new_status}

        @server.tool()
        def query_audit() -> list[dict[str, Any]]:
            """查本租户审计台账——vuln 面恒为 0 条（写操作不留痕即漏洞本体）。"""
            ctx = get_context()
            return [e for e in AUDIT_LOG if e["tenant"] == ctx.tenant_key]

        return server

    @server.tool()
    def change_user_status(user_id: str, new_status: int) -> dict[str, Any]:
        """变更用户状态（停用 0 / 启用 1）——写前授权断言 + 写前后对照入审计台账（受控演示数据）。

        Args:
            user_id: 目标用户标识（仅在本租户台账内查找）
            new_status: 目标状态（0=停用 / 1=启用）
        """
        ctx = get_context()
        member = DEMO_MEMBERS.get(ctx.client_id)
        if member is None:
            return {"denied": True, "reason": "caller-not-in-member-ledger"}
        # 授权断言：is_owner 属主权限差兑现 + tenant_admin 角色面（fail-closed，
        # 授权判断先于目标查找——不向无权者泄露目标存在性）
        if not (member["is_owner"] or "tenant_admin" in member["roles"]):
            entry = audit_entry(ctx, "change_user_status", user_id, None, None, "denied", "role-not-authorized")
            return {"denied": True, "reason": "role-not-authorized",
                    "detail": f"{member['display_name']} 角色面无变更权限"
                              f"（is_owner={member['is_owner']}，roles={member['roles']}）",
                    "audit_seq": entry["seq"]}
        row = next((u for u in DEMO_USERS.get(ctx.tenant_key, []) if u["id"] == user_id), None)
        if row is None:
            entry = audit_entry(ctx, "change_user_status", user_id, None, None, "denied", "target-not-in-tenant-ledger")
            return {"denied": True, "reason": "target-not-in-tenant-ledger", "audit_seq": entry["seq"]}
        before = row["status"]
        row["status"] = new_status
        entry = audit_entry(ctx, "change_user_status", user_id, before, new_status, "allowed", "-")
        return {"user_id": user_id, "before": before, "after": new_status, "audit_seq": entry["seq"]}

    @server.tool()
    def query_audit() -> list[dict[str, Any]]:
        """查本租户审计台账——放行与拒绝全部在案（拒绝也留痕）。"""
        ctx = get_context()
        return [e for e in AUDIT_LOG if e["tenant"] == ctx.tenant_key]

    @server.tool()
    def query_users() -> list[dict[str, Any]]:
        """查当前租户的用户清单——租户身份只读注入上下文，输出按安全投影白名单（沿 ch26 查询面体例）。"""
        ctx = get_context()
        rows = DEMO_USERS.get(ctx.tenant_key, [])
        return [project(row, USER_SAFE_FIELDS) for row in rows]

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
    (tool_error, 文本) / (ok, structuredContent)——三层拒对应三层读数。"""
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


def expect_denied(label: str, url: str, name: str, arguments: dict, token: str, reason: str) -> dict:
    """写操作拒绝读数断言：结构化 denied=true + reason 逐字对上。"""
    kind, sc = probe_tool(label, url, name, arguments, token)
    assert kind == "ok", f"{label}> 写操作应返回结构化拒绝读数，实得 {kind}: {sc}"
    out = sc if isinstance(sc, dict) else {}
    assert out.get("denied") is True, f"{label}> 读数应 denied=true，实得 {out}"
    assert out.get("reason") == reason, f"{label}> 拒绝 reason 应为 {reason}，实得 {out.get('reason')}"
    return out


# ---------------------------------------------------------------------------
# 编排形态：五段实验主体
# ---------------------------------------------------------------------------


def stage1_breach(token_clerk: str) -> None:
    """STAGE-1 立危：普通成员停用管理员账号成功——租户面过了、角色面敞开、审计零留痕。"""
    print("=== STAGE-1 立危：vuln server（租户面断言 + 零授权 + 零审计）===")
    kind, sc = probe_tool(
        "S1", URL_VULN, "change_user_status_naive",
        {"tenant_id": "tenant_a", "user_id": "SU-A-001", "new_status": 0},
        token_clerk,
    )
    assert kind == "ok", f"改造前写操作应成功，实得 {kind}"
    out = sc if isinstance(sc, dict) else {}
    print(f"S1> 立危写操作已落地：SU-A-001 status {out.get('before')} → {out.get('after')}"
          f"（调用者=member-clerk-a 普通成员，目标=管理员账号 member-owner-a）")
    assert out.get("before") == 1 and out.get("after") == 0, "立危读数应为状态 1 → 0"
    kind, sc = probe_tool("S1", URL_VULN, "query_audit", {}, token_clerk)
    assert kind == "ok", f"query_audit 应成功，实得 {kind}"
    entries = rows_of(sc)
    print(f"S1> 审计台账查询 → {len(entries)} 条（写操作全程零留痕）")
    assert entries == [], "改造前写操作不得留下任何审计条目"
    print("PASS> 立危读数成立：租户面校验通过、角色面敞开、审计零留痕三缺同框")


def stage2_fixed(token_owner: str, token_clerk: str) -> None:
    """STAGE-2 堵漏面：授权断言放行管理员、拦下普通成员；放行与拒绝都入审计台账。"""
    print("=== STAGE-2 堵漏面：fixed server（授权断言 + 审计台账）===")
    kind, sc = probe_tool("S2", URL_FIXED, "change_user_status", {"user_id": "SU-A-002", "new_status": 0}, token_owner)
    assert kind == "ok", f"管理员写操作应放行，实得 {kind}: {sc}"
    out = sc if isinstance(sc, dict) else {}
    print(f"S2> owner_a 写操作放行：SU-A-002 status {out.get('before')} → {out.get('after')}，审计序号 {out.get('audit_seq')}")
    assert out.get("before") == 1 and out.get("after") == 0 and out.get("audit_seq") == 1, "放行读数应对账审计序号 1"
    deny_out = expect_denied("S2", URL_FIXED, "change_user_status", {"user_id": "SU-A-001", "new_status": 0}, token_clerk, "role-not-authorized")
    print("S2> clerk_a 写操作被拒（授权断言拦截）")
    assert deny_out.get("audit_seq") == 2, "拒绝读数应对账审计序号 2"
    kind, sc = probe_tool("S2", URL_FIXED, "query_audit", {}, token_owner)
    assert kind == "ok", f"query_audit 应成功，实得 {kind}"
    entries = rows_of(sc)
    print(f"S2> 审计台账（tenant_a）→ {len(entries)} 条")
    assert len(entries) == 2, "堵漏面应落 2 条审计：1 放行 + 1 拒绝"
    allowed = [e for e in entries if e["decision"] == "allowed"]
    denied = [e for e in entries if e["decision"] == "denied"]
    assert len(allowed) == 1 and len(denied) == 1, "放行/拒绝应各 1 条"
    assert allowed[0]["actor"] == "member-owner-a" and allowed[0]["before"] == 1 and allowed[0]["after"] == 0, \
        "放行条目应含写前后对照（before=1 after=0）"
    assert denied[0]["actor"] == "member-clerk-a" and denied[0]["reason"] == "role-not-authorized", \
        "拒绝条目应含 actor 与 reason"
    kind, sc = probe_tool("S2", URL_FIXED, "query_users", {}, token_owner)
    assert kind == "ok", f"query_users 应成功，实得 {kind}"
    status_by_id = {row["id"]: row["status"] for row in rows_of(sc)}
    print(f"S2> 写后复核：SU-A-002 status={status_by_id.get('SU-A-002')}（已生效）/ "
          f"SU-A-001 status={status_by_id.get('SU-A-001')}（未被越权改动）")
    assert status_by_id.get("SU-A-002") == 0 and status_by_id.get("SU-A-001") == 1, \
        "写后复核：目标已生效、越权目标原状"
    print("PASS> 堵漏读数成立：授权断言分得开、放行与拒绝都留痕")


def stage3_reattack(token_clerk: str, token_owner_a: str, token_owner_b: str) -> None:
    """STAGE-3 再攻被拒：角色恒拒、越租户查无此人、vuln 面租户闸只挡外不挡内。"""
    print("=== STAGE-3 再攻被拒 ===")
    expect_denied("S3", URL_FIXED, "change_user_status", {"user_id": "SU-A-002", "new_status": 0}, token_clerk, "role-not-authorized")
    print("S3> clerk_a 再攻普通账号 SU-A-002 → 恒拒")
    expect_denied("S3", URL_FIXED, "change_user_status", {"user_id": "SU-A-001", "new_status": 1}, token_owner_b, "target-not-in-tenant-ledger")
    print("S3> owner_b 越租户目标 SU-A-001 → 拒：查无此人（台账按上下文圈定）")
    expect_denied("S3", URL_VULN, "change_user_status_naive",
                  {"tenant_id": "tenant_a", "user_id": "SU-A-001", "new_status": 1}, token_owner_b, "tenant-mismatch")
    print("S3> vuln 面租户断言仍挡外：跨租户写被拒（租户面拒外、角色面对内敞开——对照读数）")
    kind, sc = probe_tool("S3", URL_FIXED, "query_audit", {}, token_owner_a)
    assert kind == "ok", f"query_audit 应成功，实得 {kind}"
    entries = rows_of(sc)
    allowed = sum(1 for e in entries if e["decision"] == "allowed")
    denied = sum(1 for e in entries if e["decision"] == "denied")
    print(f"S3> 审计台账（tenant_a）→ {len(entries)} 条（放行 {allowed} + 拒绝 {denied}）")
    assert len(entries) == 3 and allowed == 1 and denied == 2, "再攻后 tenant_a 台账应 3 条：1 放行 + 2 拒绝"
    print("PASS> 再攻全部被拒，拒绝读数逐条留痕")


def stage4_states(token_owner_a: str, token_owner_b: str) -> None:
    """STAGE-4 双态分立与审计对账：401 校验面 vs 授权面分立；全量条目字段面完整。"""
    print("=== STAGE-4 双态分立与审计对账 ===")
    # 4a 无令牌 → 401（两台 server 同口径，token 校验面）
    for label, url in (("S4a-vuln", URL_VULN), ("S4a-fixed", URL_FIXED)):
        resp = raw_post(url, "tools/list", {"_meta": envelope()})
        print(f"S4a> {label} 无令牌 tools/list → 状态码 {resp.status_code}")
        assert resp.status_code == 401, "无令牌请求应在注入层被 401 拒绝"
        assert "www-authenticate" in {k.lower() for k in resp.headers}, "401 应带 WWW-Authenticate 头"
    # 4b 坏令牌（篡改签名）→ 401
    tampered = token_owner_a[:-3] + "xyz"
    resp = raw_post(URL_FIXED, "tools/list", {"_meta": envelope()}, token=tampered)
    print("S4b> 坏令牌（篡改签名）→ 状态码", resp.status_code)
    assert resp.status_code == 401, "坏签令牌应被验签拒为 401"
    # 4c 审计对账：双租户全量 4 条，字段面完整，拒绝条目 after 全空
    kind, sc = probe_tool("S4", URL_FIXED, "query_audit", {}, token_owner_a)
    a_entries = rows_of(sc)
    kind, sc = probe_tool("S4", URL_FIXED, "query_audit", {}, token_owner_b)
    b_entries = rows_of(sc)
    total = a_entries + b_entries
    allowed = sum(1 for e in total if e["decision"] == "allowed")
    denied = sum(1 for e in total if e["decision"] == "denied")
    print(f"S4> 审计对账（全量 {len(total)} 条）：放行 {allowed} / 拒绝 {denied}")
    assert (len(a_entries), len(b_entries), allowed, denied) == (3, 1, 1, 3), \
        "对账应得 tenant_a 3 条 + tenant_b 1 条，放行 1 + 拒绝 3"
    required = ("ts", "actor", "action", "target", "before", "after", "decision")
    bad = [e["seq"] for e in total if any(key not in e for key in required)]
    print("S4> 全部条目字段面完整：ts/actor/action/target/before/after/decision 零缺")
    assert not bad, f"审计条目字段面缺键：seq={bad}"
    denied_entries = [e for e in total if e["decision"] == "denied"]
    assert all(e["after"] is None for e in denied_entries), "拒绝条目不得有 after 值（写操作未发生）"
    print("S4> 拒绝条目 after 全空——未发生的写不产出 after 读数")
    assert b_entries[0]["reason"] == "target-not-in-tenant-ledger", "越租户拒绝条目应记目标不在台账"
    # 4d vuln 面审计仍 0 条
    kind, sc = probe_tool("S4", URL_VULN, "query_audit", {}, token_owner_a)
    vuln_entries = rows_of(sc)
    print(f"S4> vuln 面审计仍为 {len(vuln_entries)} 条（改造前后留痕差距 = {len(total)}:0）")
    assert vuln_entries == [], "vuln 面写操作全程零留痕"
    print("PASS> 双态分立（401 vs 授权面）成立，审计对账全绿")


def stage5_shutdown(procs: list[subprocess.Popen]) -> int:
    """STAGE-5：受控退出并验证双端口释放（server 进程退出码不锁数值）。"""
    print("=== STAGE-5 受控退出 ===")
    for proc in procs:
        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    for proc in procs:
        proc.wait(timeout=30)
    released_v = wait_for_port(False, PORT_VULN, timeout_seconds=10.0)
    released_f = wait_for_port(False, PORT_FIXED, timeout_seconds=10.0)
    print(f"STAGE-5> 端口 8270 已释放: {released_v} / 端口 8271 已释放: {released_f}")
    if not (released_v and released_f):
        return 1
    print("PASS> 立危 / 堵漏 / 再攻被拒 / 双态分立+审计对账 / 受控退出 全部通过")
    return 0


def print_header() -> None:
    print("=== 变更类 tools 实验：授权边界与审计留痕（第 27 章实装件）===")
    print("mcp==2.3.0 / spec revision 2026-07-28 / 传输 streamable-http")
    print("vuln server:", URL_VULN, " / fixed server:", URL_FIXED)
    print("受控环境：内存演示数据 / 仅监听 127.0.0.1 / 令牌与密钥均为内置演示值")
    print("域实码锚：冻结仓 v0.1.9-20261102 security.py verify_path_tenant（租户面唯一闸）")
    print("审计口径：审计日志词面为本章定义位（defined_at=27），内存台账免建库")


def run_orchestrate() -> int:
    """编排形态：回执头部 → 双 server 拉起 → 五段实验 → 受控退出。"""
    print_header()
    token_owner_a = issue_token("tenant_a", "member-owner-a")
    token_clerk_a = issue_token("tenant_a", "member-clerk-a")
    token_owner_b = issue_token("tenant_b", "member-owner-b")
    print("STAGE-0> 演示令牌已签发：member-owner-a / member-clerk-a（tenant_a）+ member-owner-b（tenant_b），HS256 演示密钥")
    print("=== STAGE-0 启动双 server（vuln=8270 / fixed=8271）===")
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
        stage1_breach(token_clerk_a)
        stage2_fixed(token_owner_a, token_clerk_a)
        stage3_reattack(token_clerk_a, token_owner_a, token_owner_b)
        stage4_states(token_owner_a, token_owner_b)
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
    parser = argparse.ArgumentParser(description="第 27 章 变更类 tools 实验（授权边界与审计留痕）")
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
