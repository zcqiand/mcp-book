"""带 token 校验的 server 与受控攻击面对照实验（第 14 章示例）。

【受控环境声明】本文件与配套实验全部是教学演示环境：演示数据是内存字典
（进程退出即消失）、只监听本机回环 127.0.0.1、无真实数据库、无真实凭据、
无对外网络访问。「攻击面演示」的目的是量出加鉴权前后风险读数的变化，
供读者建立量化直觉——这是教学演示，不是攻击教程；所有删除操作都只发生在
演示字典里。

两种运行形态（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch14/server_auth.py                 # 编排形态（默认）
    .venv/Scripts/python.exe lab/ch14/server_auth.py --serve-authed  # 服务形态：带 token 校验的 server
    .venv/Scripts/python.exe lab/ch14/server_auth.py --serve-open    # 服务形态：无鉴权对照 server

编排形态一次跑完四段：
    STAGE-1 无鉴权攻击面基线（受控）：匿名直呼三个工具——工具面全暴露、
      10 条演示记录可匿名读、危险删除工具可匿名调用（在受控演示数据上
      实删一条量读数）；这是「改造前」的基线画像；
    STAGE-2 token 校验落地：匿名请求 401 + WWW-Authenticate；过期/篡改/
      错 aud/alg=none 四类坏 token 全拒；RS256 合法 token 放行
      （签发方持私钥，server 只持公钥——非对称校验面）；
    STAGE-3 最小权限对照：只有无关 scope 的 token 被路由级门禁
      403 insufficient_scope 拒在门外；viewer token（只读）可列可读但
      删除被工具层 scope 门禁拒绝；operator token（读+写）删除放行——
      攻击面读数逐项收缩，收尾输出前后对照表；
    STAGE-4 受控退出并验证端口释放。
全程读数打印 stdout，退出码 0=全部断言通过、1=任一失败。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    pyjwt[crypto]>=2.10.1（venv 实装 2.15.1；2.10.1 双版本兼容对照见
      回执 ch14-inspect-2101.txt——拒绝面异常类型逐项一致）
    cryptography==51.0.1（pyjwt[crypto] 的 extra 实装，RS256 依赖）
    python 3.10.11（mcp-book 仓 venv 实测）

SDK 2.3.0 鉴权接缝（inspect 实测，回执 ch14-inspect.txt）：
- MCPServer(auth=AuthSettings(...), token_verifier=...) 是 SDK 原生接缝，
  两者必须同给或同缺（__init__ 配对校验，单给其一 ValueError）；
- run() 装配段（mcpserver/server.py）把 token_verifier 织进两层中间件：
  BearerAuthBackend 在请求进入协议处理前调 verify_token（返回 None 即拒），
  AuthContextMiddleware 把验签结果放进 contextvar，工具 handler 里用
  get_access_token() 取回；
- AuthSettings.required_scopes 是路由级门禁（RequireAuthMiddleware 逐
  scope 核对，缺则 403 insufficient_scope）；工具级差异（读放行/写拒绝）
  SDK 不管，在 handler 里逐工具自查——两层叠加才是最小权限面。

协议层口径（P001 全称断言限定）：本实验全部走 spec 2026-07-28 revision
的 modern 路径（MCP-Protocol-Version / MCP-Method / mcp-name 头 + _meta
信封，ch10-ch12 实测口径）；2026-07-28 无连接握手与 session，裸探针
无需先 initialize。

实测回执：output/xr-know-027/_work/receipts/ch14-auth-run.txt
（编排形态一次完整运行的命令+结果逐字留档）
"""

import argparse
import asyncio
import base64
import json
import logging
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# httpx2 客户端每条请求都打一行 INFO 日志，与实验读数混排会把回执打花；
# 实验需要的 HTTP 层读数由 raw_probe 自己打印，这里把库日志压到 WARNING
logging.getLogger("httpx2").setLevel(logging.WARNING)

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import httpx2
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import AnyHttpUrl

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError

HOST = "127.0.0.1"
PORT_AUTH = 8216  # 避开 ch9 的 8210 / ch10 的 8211-8213 / ch11 的 8214 / ch12 的 8215
PORT_OPEN = 8217  # 无鉴权对照 server 独立端口，与 authed server 分进程分端口
URL_AUTH = f"http://{HOST}:{PORT_AUTH}/mcp"
URL_OPEN = f"http://{HOST}:{PORT_OPEN}/mcp"

# 协议基准与 SDK 冻结口径一致（version-lock.json：mcp==2.3.0 / spec 2026-07-28）
PROTOCOL_VERSION = "2026-07-28"

# _meta 信封键名（ch11/ch12 实测口径）：裸探针必须带齐信封才能走到工具层
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"

# token 三元组：签发方/受众/密钥。受众取 authed server 自身 URL——RFC 8707
# 资源指示器的最小落法：token 明确声明「只发给这个 server」，别的服务捡到也用不了
ISSUER = "https://auth.demo.lab-book.example"
AUDIENCE = f"http://{HOST}:{PORT_AUTH}"
# RFC 7518 §3.2：HS256 密钥下限 32 字节，PyJWT 对短密钥实发
# InsecureKeyLengthWarning（ch14-inspect-shortkey.txt 补档实测）——演示密钥同样按生产口径给足长度；
# 且演示密钥必须明示不可用于生产：对称算法的密钥就是信任本身
DEMO_HS_SECRET = "demo-hs256-secret-0123456789abcdef-0123456789abcdef"

# 服务形态经环境变量拿公钥 PEM（编排形态=签发方生成密钥对，公钥交给 server）；
# 变量名带 PROBE 前缀，标明这是实验通道，不是 SDK 的配置项
ENV_PUBLIC_PEM = "AUTH_PROBE_PUBLIC_PEM"

# 10 条记录条目与第 9 章逐字一致（_w14_frag_check 伴核对脚本实测）：实验只动
# 鉴权面，读者跨章对照业务数据零变化；容器由 ch9 的 list 改 dict，为的是删除
# 工具 O(1) 定位，不必按 id 线性扫描
TEST_RECORDS = {
    "REC-001": {"record_id": "REC-001", "lab_name": "检测一室", "sample_code": "S-2024-0101", "item": "混凝土抗压强度", "conclusion": "合格"},  # 演示数据
    "REC-002": {"record_id": "REC-002", "lab_name": "检测一室", "sample_code": "S-2024-0102", "item": "混凝土抗压强度", "conclusion": "不合格"},  # 演示数据
    "REC-003": {"record_id": "REC-003", "lab_name": "检测一室", "sample_code": "S-2024-0103", "item": "钢筋屈服强度", "conclusion": "合格"},  # 演示数据
    "REC-004": {"record_id": "REC-004", "lab_name": "检测一室", "sample_code": "S-2024-0104", "item": "水泥安定性", "conclusion": "合格"},  # 演示数据
    "REC-005": {"record_id": "REC-005", "lab_name": "检测二室", "sample_code": "S-2024-0201", "item": "钢筋拉伸强度", "conclusion": "合格"},  # 演示数据
    "REC-006": {"record_id": "REC-006", "lab_name": "检测二室", "sample_code": "S-2024-0202", "item": "防水卷材不透水性", "conclusion": "不合格"},  # 演示数据
    "REC-007": {"record_id": "REC-007", "lab_name": "检测二室", "sample_code": "S-2024-0203", "item": "砂浆稠度", "conclusion": "合格"},  # 演示数据
    "REC-008": {"record_id": "REC-008", "lab_name": "环境实验室", "sample_code": "S-2024-0301", "item": "室内空气甲醛浓度", "conclusion": "合格"},  # 演示数据
    "REC-009": {"record_id": "REC-009", "lab_name": "环境实验室", "sample_code": "S-2024-0302", "item": "室内空气苯浓度", "conclusion": "不合格"},  # 演示数据
    "REC-010": {"record_id": "REC-010", "lab_name": "环境实验室", "sample_code": "S-2024-0303", "item": "土壤pH值", "conclusion": "合格"},  # 演示数据
}

LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]


# 鉴权面开关：build_server 按构造参数拨动。模块级旗标而非参数透传，
# 是因为工具 handler 里只拿得到 get_access_token() 的 contextvar——
# SDK 没有把「server 配置」传进 handler 的通道，旗标是同一套注册代码
# 兼容两种门配置的最短通路
AUTH_ENABLED = False


def error_payload(error_code: str, message: str, hint: str) -> str:
    """把结构化错误负载序列成 JSON 文本塞进 ToolError（ch12 同款写法）。

    为什么负载走 message 文本：2.3.0 实测 isError=true 的结果不带
    structuredContent（ch12 实锚），content 文本是模型唯一能读到的失败
    说明；字段名保持业务侧 snake_case 口径（W2 双轨）。
    """
    return json.dumps({"error_code": error_code, "message": message, "hint": hint}, ensure_ascii=False)


class JwtTokenVerifier:
    """PyJWT 验签器：实现 SDK 的 TokenVerifier 协议。

    SDK 只约定一个方法——verify_token(token) 返回 AccessToken（放行，
    携带主体与 scope）或 None（拒绝）。校验的全部业务规则（信任谁的签名、
    接受哪个受众、拒绝哪些算法）都收在这一个类里，MCPServer 不需要知道
    token 长什么样——这正是把鉴权和业务面解耦的接缝。
    """

    def __init__(self, keys: dict[str, object], issuer: str, audience: str) -> None:
        # keys：算法 -> 验签密钥的白名单映射。设计成映射而非单个密钥，
        # 是为了 HS256（对称，演示快）与 RS256（非对称，server 只持公钥）
        # 共存时按 header.alg 精确取钥匙；白名单外的算法（none 等）在此拦截
        self._keys = keys
        self._issuer = issuer
        self._audience = audience

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            alg = jwt.get_unverified_header(token).get("alg")
        except jwt.InvalidTokenError:
            # 连 header 都解不开的不是 JWT——不需要更细的拒绝理由，直接拒
            return None
        key = self._keys.get(alg)
        if key is None:
            # 白名单外算法一律拒：不信任请求方声明的算法（alg 混淆是 JWT
            # 历史上的真实攻击族，PyJWT 的 algorithms 参数是官方防线）
            return None
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[alg],
                audience=self._audience,  # aud 对不上=这张票不是发给本 server 的
                issuer=self._issuer,      # iss 对不上=签名方不在信任清单里
            )
        except jwt.InvalidTokenError as exc:
            # 过期/篡改/错 aud/错 iss 到这里全部收敛成一个 None——中间件层
            # 只需要「拒」，具体原因进 server 日志，不回给客户端（防探测）
            print(f"VERIFY-REJECT> {type(exc).__name__}: {exc}")
            return None
        # scope 沿用 OAuth 口径：空格分隔的单值 claim，进 AccessToken 时拆列表
        scopes = str(claims.get("scope", "")).split()
        return AccessToken(
            token=token,
            client_id=str(claims.get("sub", "unknown")),
            scopes=scopes,
            expires_at=int(claims["exp"]),
            subject=str(claims.get("sub", "unknown")),
            claims=claims,
        )


def require_scope(scope: str) -> AccessToken | None:
    """工具级 scope 门禁：路由级 403 之后的第二层。

    为什么不只用路由级 required_scopes：那是全体工具一刀切，做不到
    「读放行、写拒绝」。写操作单独收紧要在 handler 里逐工具核对——
    这正是最小权限原则的落点：每个工具只拿它完成职责所必需的授权。

    为什么带 AUTH_ENABLED 开关：对照实验要求两台 server 工具面逐字一致，
    唯一变量是鉴权配置——门禁逻辑只在鉴权面打开时生效，无鉴权对照
    server 上同一实现直接放行（首跑实测：不设开关会把基线读数也拦掉）。
    """
    if not AUTH_ENABLED:
        return None
    token = get_access_token()
    # 路由门禁在前，正常路径下 token 必非 None；防御分支只兜配置错误
    if token is None:
        raise ToolError(error_payload("SCOPE_DENIED", "本请求未携带有效凭据", "检查 Authorization 头"))
    if scope not in (token.scopes or []):
        raise ToolError(error_payload(
            "SCOPE_DENIED",
            f"scope 不足：本工具需要 {scope}，token 实际持有 {token.scopes}",
            "向签发方申请对应 scope 的新 token",
        ))
    return token


def build_server(*, authed: bool) -> MCPServer:
    """按鉴权开关构造 server，两台共用同一套工具注册。

    为什么用工厂而不是两个模块级 server：对照实验的公平性要求
    「改造前后工具面逐字一致」，唯一变量只能是鉴权配置——
    同一段注册代码保证这一点，读者 diff 两台 server 时差异只会在
    MCPServer 构造参数上。
    """
    token_verifier = None
    auth = None
    if authed:
        keys: dict[str, object] = {"HS256": DEMO_HS_SECRET}
        pem_path = os.environ.get(ENV_PUBLIC_PEM)
        if pem_path:
            # 编排形态把公钥 PEM 经环境变量递进来：签发方持私钥、server 只持
            # 公钥——RS256 的安全价值正是不共享签名能力本身
            keys["RS256"] = serialization.load_pem_public_key(open(pem_path, "rb").read())
        token_verifier = JwtTokenVerifier(keys, issuer=ISSUER, audience=AUDIENCE)
        auth = AuthSettings(
            issuer_url=AnyHttpUrl(ISSUER),
            resource_server_url=AnyHttpUrl(AUDIENCE),
            # 路由级门禁：进协议处理前先核对 records:read，与 token 无关的
            # 流量连工具清单都看不到（STAGE-3 实测 403）
            required_scopes=["records:read"],
            # aud 由验签器自行核对（decode 的 audience 参数）——关掉中间件的
            # resource 字段复检，避免两处重复配置口径打架
            validate_token_resource=False,
        )
    global AUTH_ENABLED
    AUTH_ENABLED = authed
    server = MCPServer(
        name="lab-query-auth" if authed else "lab-query-open",
        token_verifier=token_verifier,
        auth=auth,
    )

    @server.tool()
    def list_labs() -> list[dict[str, str]]:
        """返回全部实验室的清单（演示数据）。"""
        return LABS

    @server.tool()
    def get_test_records(lab_name: str | None = None) -> list[dict[str, str]]:
        """查询检测记录（演示数据）。

        Args:
            lab_name: 可选过滤条件，传实验室名则只返回该室的记录
        """
        require_scope("records:read")
        rows = list(TEST_RECORDS.values())
        if lab_name is not None:
            rows = [row for row in rows if row["lab_name"] == lab_name]
        return rows

    @server.tool()
    def delete_test_record(record_id: str) -> dict[str, object]:
        """删除一条检测记录（危险写操作演示；只作用于受控演示数据）。

        Args:
            record_id: 待删除的记录编号，须已入库
        """
        require_scope("records:write")
        if record_id not in TEST_RECORDS:
            raise ToolError(error_payload("RECORD_NOT_FOUND", f"记录编号不存在: {record_id}", "先用 get_test_records 取有效编号"))
        removed = TEST_RECORDS.pop(record_id)
        return {"status": "deleted", "record_id": record_id, "removed_item": removed["item"], "remaining": len(TEST_RECORDS)}

    return server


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


def raw_probe(label: str, url: str, method: str, params: dict, name: str | None = None, token: str | None = None) -> httpx2.Response:
    """发一发 2026-07-28 口径的裸 JSON-RPC 请求并打印 HTTP 层原貌。

    token 参数是本实验对 ch11/ch12 探针的唯一定制：攻击者与合法客户端
    的差异在 wire 上只有 Authorization 头一行——鉴权面读数（401/403 的
    状态码与 WWW-Authenticate 头）必须在 HTTP 层看才有说服力。
    """
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "MCP-Method": method,
        # tools/call 属 name-bearing 方法：mcp-name 头须与报文 name 逐字一致
        # （ch11/ch12 实测口径），否则 -32020 会混进鉴权读数里
        **({"mcp-name": name} if name is not None else {}),
        **({"Authorization": f"Bearer {token}"} if token is not None else {}),
    }
    with httpx2.Client(timeout=10.0) as http:
        response = http.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)
        print(f"{label}> 状态码:", response.status_code)
        if "www-authenticate" in {key.lower() for key in response.headers}:
            print(f"{label}> WWW-Authenticate:", response.headers["www-authenticate"][:200])
        print(f"{label}> 响应体首 200 字:", response.text[:200])
        return response


def rows_of(result: dict) -> list:
    """从 tools/call 成功结果里取记录清单。

    get_test_records 返回 list——SDK 的 structuredContent 是 dict 型，
    列表值按实测形态装在什么键下以 wire 原貌为准，两个候选键兜住。
    """
    sc = result.get("structuredContent")
    if isinstance(sc, list):
        return sc
    if isinstance(sc, dict) and "result" in sc:
        return sc["result"]
    return result.get("result", [])


def envelope() -> dict:
    """构造 modern 请求的 params._meta 信封（键名字面与 SDK _make_modern_stamp 一致）。"""
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_INFO: {"name": "raw-probe", "version": "0.0.1"},
        META_CLIENT_CAPABILITIES: {},
    }


def call_tool_payload(label: str, url: str, name: str, arguments: dict, token: str | None) -> dict | None:
    """裸探针 tools/call 并按形态分派：error 信封 / isError 结果 / 正常 result。

    三种形态对应三层拒绝：协议层（error 信封）、鉴权层（401/403 状态码，
    在 raw_probe 打印）、工具层（isError=true 负载）——返回值只装
    result.result 或 isError 负载文本，调用方按段断言。
    """
    resp = raw_probe(label, url, "tools/call", {"name": name, "arguments": arguments, "_meta": envelope()}, name=name, token=token)
    body = resp.json()
    if "error" in body:
        return {"error": body["error"]}
    result = body.get("result", {})
    if result.get("isError"):
        text = result["content"][0]["text"]
        return {"is_error": text}
    return {"result": result.get("result") if "result" in result else result.get("structuredContent", result)}


def issue_jwt(sub: str, scopes: list[str], key: object, algorithm: str, *, expires_in: int = 3600) -> str:
    """签发实验用 token（编排形态=签发方一侧）。

    claims 五件套：iss（谁签的）/ aud（发给谁）/ sub（主体）/ scope（授权面，
    空格分隔）/ exp（寿命）——生产里前四个就是 JWT 与纯随机 token 的本质差距，
    server 每条请求都能从 token 本身读出「谁、被授权干什么、到什么时候」。
    """
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": sub,
        "scope": " ".join(scopes),
        "iat": now,
        "exp": now + expires_in,
        "jti": f"exp-{now}-{sub}",
    }
    return jwt.encode(claims, key, algorithm=algorithm)


def tampered_variant(good_token: str) -> str:
    """真篡改样张：改 sub/scope 后重编 payload 段但不重签。

    为什么不直接改 base64 字符：那只会打断 base64 解码得到 DecodeError，
    走不到验签一步；改 claim 内容再重编段，签名与载荷不匹配才会触发
    InvalidSignatureError——这才是「伪造身份」攻击的真形态。
    """
    header, payload, signature = good_token.split(".")

    def b64url(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["sub"] = "attacker"
    claims["scope"] = "records:read records:write"
    return header + "." + b64url(json.dumps(claims).encode()) + "." + signature


def alg_none_variant(good_token: str) -> str:
    """构造 alg=none 样张：header 声明不签名，载荷原样。

    这是 JWT 历史上真实出现过的一族漏洞（客户端库信任 header.alg）；
    预期能走到 server 并被验签器的算法白名单拒掉。
    """
    header, payload, _ = good_token.split(".")

    def b64url(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    none_header = b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    return none_header + "." + payload + "."


async def stage1_open_attack_surface() -> int:
    """STAGE-1：无鉴权攻击面基线（受控）——「改造前」画像。

    攻击者不需要任何凭据：工具清单全暴露、演示记录全可读、危险删除工具
    可直接调用。全部操作落在受控演示字典上（明示口径），量出的读数是
    STAGE-3 对照表的左列。
    """
    print("=== STAGE-1 无鉴权攻击面基线（受控演示环境，端口 %d）===" % PORT_OPEN)
    resp = raw_probe("OPEN-LIST", URL_OPEN, "tools/list", {"_meta": envelope()})
    tools = resp.json()["result"]["tools"]
    print("OPEN-LIST> 匿名可见工具:", [tool["name"] for tool in tools])
    assert len(tools) == 3, "无鉴权 server 的工具面应全暴露"
    resp = raw_probe(
        "OPEN-READ", URL_OPEN, "tools/call",
        {"name": "get_test_records", "arguments": {}, "_meta": envelope()},
        name="get_test_records",
    )
    rows = rows_of(resp.json()["result"])
    print("OPEN-READ> 匿名可读演示记录数:", len(rows))
    assert len(rows) == 10, "10 条演示记录应可匿名全读"
    resp = raw_probe(
        "OPEN-DELETE", URL_OPEN, "tools/call",
        {"name": "delete_test_record", "arguments": {"record_id": "REC-001"}, "_meta": envelope()},
        name="delete_test_record",
    )
    result = resp.json()["result"]
    print("OPEN-DELETE> 匿名删除结果:", result["content"][0]["text"])
    assert result["isError"] is not True, "无鉴权 server 危险工具应可匿名调用"
    resp = raw_probe(
        "OPEN-REAFTER", URL_OPEN, "tools/call",
        {"name": "get_test_records", "arguments": {}, "_meta": envelope()},
        name="get_test_records",
    )
    after = rows_of(resp.json()["result"])
    print("OPEN-REAFTER> 删除后记录数:", len(after))
    assert len(after) == 9, "删除应实际生效（受控演示数据）"
    print("STAGE-1> 判读: 无鉴权=3 工具全暴露 / 10 条记录可读 / 危险工具可写——攻击面全开")
    return 0


def bad_token_rejections(operator_token: str) -> list[tuple[str, int]]:
    """STAGE-2：四类坏 token + 匿名逐个打 authed server，全部应 401。"""
    cases: list[tuple[str, str | None]] = [
        ("ANON", None),
        ("EXPIRED", issue_jwt("operator", ["records:read", "records:write"], DEMO_HS_SECRET, "HS256", expires_in=-3600)),
        ("TAMPERED", tampered_variant(operator_token)),
        ("ALG-NONE", alg_none_variant(operator_token)),
    ]
    # 错 aud：签给别的服务的 token——即使签名真实有效也不应收
    wrong_aud = issue_jwt("operator", ["records:read", "records:write"], DEMO_HS_SECRET, "HS256")
    header, payload, signature = wrong_aud.split(".")

    def b64url(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["aud"] = "https://other-service.example"
    wrong_aud = header + "." + b64url(json.dumps(claims).encode()) + "." + signature
    cases.insert(3, ("WRONG-AUD", wrong_aud))

    readings: list[tuple[str, int]] = []
    for label, token in cases:
        resp = raw_probe(
            f"AUTH-{label}", URL_AUTH, "tools/call",
            {"name": "list_labs", "arguments": {}, "_meta": envelope()},
            name="list_labs", token=token,
        )
        readings.append((label, resp.status_code))
        assert resp.status_code == 401, f"{label} 应被 401 拒绝"
        assert "www-authenticate" in {key.lower() for key in resp.headers}, "401 应带 WWW-Authenticate"
    return readings


def stage2_3_authed(public_pem_path: str, private_key: object) -> list[tuple[str, int]]:
    """STAGE-2 + STAGE-3：token 校验落地与最小权限对照（authed server）。"""
    print("=== STAGE-2 token 校验落地（端口 %d）===" % PORT_AUTH)
    operator_token = issue_jwt("operator", ["records:read", "records:write"], DEMO_HS_SECRET, "HS256")
    readings = bad_token_rejections(operator_token)
    print("STAGE-2> 坏 token 拒绝读数:", readings)
    # RS256 合法 token：签发方持私钥签名，server 只持公钥验——非对称面实测
    rs_token = issue_jwt("rs-operator", ["records:read", "records:write"], private_key, "RS256")
    resp = raw_probe(
        "AUTH-RS256", URL_AUTH, "tools/list", {"_meta": envelope()}, token=rs_token,
    )
    tools = resp.json()["result"]["tools"]
    print("AUTH-RS256> RS256 合法 token 可见工具:", [tool["name"] for tool in tools])
    assert resp.status_code == 200 and len(tools) == 3, "RS256 合法 token 应放行且工具面完整"
    print("STAGE-2> 判读: 匿名与四类坏 token 全 401（WWW-Authenticate 带 resource_metadata）；")
    print("STAGE-2>        HS256/RS256 双算法合法 token 放行——校验面就位")

    print("=== STAGE-3 最小权限对照 ===")
    # 无关 scope：token 真实有效，但没有 records:read——路由级门禁拒之门外
    noscope_token = issue_jwt("guest", ["profile:read"], DEMO_HS_SECRET, "HS256")
    resp = raw_probe(
        "AUTH-NOSCOPE", URL_AUTH, "tools/list", {"_meta": envelope()}, token=noscope_token,
    )
    print("AUTH-NOSCOPE> 状态码:", resp.status_code, "| WWW-Authenticate:", resp.headers.get("www-authenticate", "")[:160])
    assert resp.status_code == 403, "缺 records:read 的合法 token 应 403 insufficient_scope"
    print("AUTH-NOSCOPE> 判读: 鉴权与授权两分——验签过了，scope 门禁照样拒")

    viewer_token = issue_jwt("viewer", ["records:read"], DEMO_HS_SECRET, "HS256")
    resp = raw_probe("AUTH-VIEWER-LIST", URL_AUTH, "tools/list", {"_meta": envelope()}, token=viewer_token)
    assert resp.status_code == 200, "viewer token 应过路由门禁"
    resp = raw_probe(
        "AUTH-VIEWER-READ", URL_AUTH, "tools/call",
        {"name": "get_test_records", "arguments": {}, "_meta": envelope()},
        name="get_test_records", token=viewer_token,
    )
    rows = rows_of(resp.json()["result"])
    print("AUTH-VIEWER-READ> viewer 可读记录数:", len(rows))
    assert len(rows) == 10, "viewer 只读 scope 应可全读"
    resp = raw_probe(
        "AUTH-VIEWER-DELETE", URL_AUTH, "tools/call",
        {"name": "delete_test_record", "arguments": {"record_id": "REC-002"}, "_meta": envelope()},
        name="delete_test_record", token=viewer_token,
    )
    result = resp.json()["result"]
    print("AUTH-VIEWER-DELETE> isError:", result["isError"])
    print("AUTH-VIEWER-DELETE> content[0].text:", result["content"][0]["text"])
    assert result["isError"] is True, "viewer 缺 records:write 应被工具层拒绝"
    assert "SCOPE_DENIED" in result["content"][0]["text"], "拒绝负载应带 SCOPE_DENIED 错误码"
    print("AUTH-VIEWER-DELETE> 判读: 同一张合法 token，读放行、写拒绝——工具层最小权限面")

    resp = raw_probe(
        "AUTH-OPERATOR-DELETE", URL_AUTH, "tools/call",
        {"name": "delete_test_record", "arguments": {"record_id": "REC-001"}, "_meta": envelope()},
        name="delete_test_record", token=operator_token,
    )
    result = resp.json()["result"]
    print("AUTH-OPERATOR-DELETE> 删除结果:", result["content"][0]["text"])
    assert result["isError"] is not True, "operator 持 records:write 应删除放行"
    resp = raw_probe(
        "AUTH-OPERATOR-REAFTER", URL_AUTH, "tools/call",
        {"name": "get_test_records", "arguments": {}, "_meta": envelope()},
        name="get_test_records", token=operator_token,
    )
    after = rows_of(resp.json()["result"])
    print("AUTH-OPERATOR-REAFTER> 删除后记录数:", len(after))
    assert len(after) == 9
    print("STAGE-3> 判读: 403 路由门禁 + 工具层 scope 核对，攻击面逐项收缩")
    return readings


def print_surface_table(readings: list[tuple[str, int]]) -> None:
    """收尾输出攻击面前后对照表（全部为本次实测读数，非推演值）。"""
    print("=== 攻击面对照表（实测读数汇总）===")
    print("维度                        改造前(8217 无鉴权)    改造后(8216 token 校验)")
    print("匿名可调用工具数            3                      0（401）")
    print("匿名可读演示记录数          10                     0")
    print("危险删除工具匿名可达        是                     否（401）")
    print("坏 token(过期/篡改/错标)    -（无需 token）         4/4 拒绝 401:", readings)
    print("仅读 scope 可删记录         -（匿名即可删）         否（工具层 SCOPE_DENIED）")
    print("合法 operator 删除          匿名即可               需 records:write（HS256/RS256 均可）")


def launch_serve(args: list[str], env_extra: dict[str, str] | None = None) -> tuple[subprocess.Popen, object]:
    """拉起服务形态子进程：独立进程组（CTRL_BREAK 只能发给进程组，ch10/ch11 同款）。"""
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), *args],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        env=env,
    )
    return proc, log


def shutdown_serve(proc: subprocess.Popen, port: int, label: str) -> bool:
    """受控退出并验证端口释放（退出码不锁数值，Windows 实测为 3）。"""
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    proc.wait(timeout=30)
    closed = wait_for_port(False, port, timeout_seconds=10.0)
    print(f"STAGE-4> {label} 端口 {port} 已释放:", closed)
    return closed


def run_serve(authed: bool) -> None:
    """服务形态：阻塞在 run() 里常驻，直到编排形态发来退出信号。"""
    server = build_server(authed=authed)
    server.run(
        transport="streamable-http",
        host=HOST,
        port=PORT_AUTH if authed else PORT_OPEN,
        streamable_http_path="/mcp",
    )


def run_orchestrate() -> int:
    """编排形态：两台 server 依序启动 → 三段实验 → 受控退出。

    为什么串行两台而非并行：STAGE-1 的匿名读数必须在无鉴权 server 上量，
    STAGE-2/3 的读数必须在 authed server 上量——串行复用同一套探针代码，
    端口与进程生命周期也更好收拾。
    """
    print("=== STAGE-0 签发方准备：生成 RSA 密钥对（RS256 对照面）===")
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pem_file = tempfile.NamedTemporaryFile("wb", suffix=".pem", delete=False)
    pem_file.write(public_pem)
    pem_file.close()
    print("STAGE-0> 私钥留在编排进程（签发方），公钥 PEM 经环境变量交 server")

    print("=== STAGE-0 启动无鉴权对照 server（port=%d）===" % PORT_OPEN)
    open_proc, open_log = launch_serve(["--serve-open"])
    try:
        if not wait_for_port(True, PORT_OPEN):
            print("FAIL> 无鉴权 server 30s 未就绪")
            return 1
        asyncio.run(stage1_open_attack_surface())
    finally:
        ok_open = shutdown_serve(open_proc, PORT_OPEN, "无鉴权对照") if open_proc.poll() is None else False
        open_log.close()

    print("=== STAGE-0 启动带 token 校验 server（port=%d）===" % PORT_AUTH)
    auth_proc, auth_log = launch_serve(["--serve-authed"], env_extra={ENV_PUBLIC_PEM: pem_file.name})
    try:
        if not wait_for_port(True, PORT_AUTH):
            print("FAIL> authed server 30s 未就绪")
            return 1
        operator_token = issue_jwt("operator", ["records:read", "records:write"], DEMO_HS_SECRET, "HS256")
        readings = stage2_3_authed(pem_file.name, private_key)
        print_surface_table(readings)
    except AssertionError as exc:
        print(f"FAIL> 断言失败: {exc}")
        return 1
    finally:
        ok_auth = shutdown_serve(auth_proc, PORT_AUTH, "token 校验") if auth_proc.poll() is None else False
        auth_log.close()

    if not (ok_open and ok_auth):
        return 1
    print("PASS> 无鉴权基线 / token 校验落地 / 最小权限对照 / 受控退出 全部通过")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="第 14 章带 token 校验的 server 与受控攻击面对照实验")
    parser.add_argument("--serve-authed", action="store_true", help="以服务形态运行带 token 校验的 server")
    parser.add_argument("--serve-open", action="store_true", help="以服务形态运行无鉴权对照 server")
    args = parser.parse_args()
    if args.serve_authed:
        run_serve(authed=True)
        return 0
    if args.serve_open:
        run_serve(authed=False)
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate()


if __name__ == "__main__":
    sys.exit(main())
