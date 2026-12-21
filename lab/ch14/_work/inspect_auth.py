"""ch14 inspect 探针：SDK 2.3.0 鉴权接缝 + PyJWT 实测面（一次性探针，不出书）。

用途：为 lab/ch14/server_auth.py 选定最贴 SDK 的 token 校验路线。
输入：无（全部读本机 venv 实装面；双版本兼容对照由编排命令以 PYTHONPATH 注入
pyjwt==2.10.1 目标目录重跑本脚本，正文口径 pyjwt[crypto]>=2.10.1）。
Output：stdout 全量读数，由编排命令重定向到 _work/receipts/ch14-inspect.txt。
是否确定性：是（同环境同输出；RS256 密钥为运行时生成，仅打印摘要）。
复用提示：ch14 交稿后即废弃；升级 SDK/PyJWT 版本时重跑核对接缝是否漂移。
首跑勘误（v2 修正）：demo 密钥须 ≥32 字节（PyJWT 2.15.1 发 InsecureKeyLengthWarning，
RFC 7518 §3.2 下限）；篡改样张须改 claim 后重编 payload 段（改 base64 字符只会得
DecodeError，不触发验签路径）；alg=none 样张 header 须真写 "none"。
"""

import base64
import inspect
import json
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")

import jwt
from importlib.metadata import version

print("=== 1 环境与版本（version-lock 冻结口径核对）===")
print("python:", sys.version.split()[0])
print("mcp:", version("mcp"), "(冻结口径 ==2.3.0)")
print("pyjwt:", version("pyjwt"), "(mcp SDK 约束 pyjwt[crypto]>=2.10.1；双仓基线 ==2.10.1)")
print("cryptography:", version("cryptography"), "(pyjwt[crypto] 的 extra 实装)")
print("mcp-types:", version("mcp-types"))

print()
print("=== 2 SDK 鉴权接缝实装面 ===")
from mcp.server import MCPServer
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

params = inspect.signature(MCPServer.__init__).parameters
print("MCPServer.__init__ 鉴权相关参数:")
print("  token_verifier =", params["token_verifier"].default, "| 类型:", params["token_verifier"].annotation)
print("  auth =", params["auth"].default, "| 类型:", params["auth"].annotation)

print()
print("TokenVerifier 协议（mcp/server/auth/provider.py:124 实锚）:")
print("  ", inspect.getsource(TokenVerifier).splitlines()[0])
print("  verify_token 签名:", inspect.signature(TokenVerifier.verify_token))
print("  语义: 返回 AccessToken=放行并携带主体/scope; 返回 None=拒绝")

print()
print("AccessToken 字段（验签成功后 server 侧持有的主体信息）:")
fields = list(AccessToken.model_fields.keys())
print("  ", fields)
tok = AccessToken(token="t", client_id="demo-client", scopes=["records:read"], expires_at=9, claims={"iss": "x"})
print("  构造读数:", tok.client_id, tok.scopes, "| scopes/list 类型:", type(tok.scopes).__name__)

print()
print("AuthSettings 字段:")
print("  ", list(AuthSettings.model_fields.keys()))
print("  required_scopes 语义=路由级门禁(RequireAuthMiddleware 逐 scope 核对, 缺则 403 insufficient_scope)")

print()
print("run() 装配点（mcpserver/server.py 装配段实锚）:")
import mcp.server.mcpserver.server as msrv
src = inspect.getsource(msrv)
lines = src.splitlines()
for i, line in enumerate(lines, 1):
    if "BearerAuthBackend(" in line or "RequireAuthMiddleware(streamable_http_app" in line or "Middleware(AuthContextMiddleware)" in line:
        print(f"  L{i}: {line.strip()}")
print("  配对校验（__init__）: auth 与 token_verifier 必须同给或同缺，单给其一 ValueError")

print()
print("get_access_token 落点:", inspect.getsourcefile(get_access_token))
print("  语义: 工具 handler 内可取本请求验签后的 AccessToken（AuthContextMiddleware 写 contextvar）")

print()
print("=== 3 PyJWT 实测面（HS256/RS256）===")
ISSUER = "https://auth.demo.lab-book.example"
AUDIENCE = "http://127.0.0.1:8216"
# RFC 7518 §3.2：HS256 密钥下限 32 字节；2.15.1 对短密钥发 InsecureKeyLengthWarning
# （首跑 30 字节实触发，见回执首跑段勘误）——演示密钥同样按生产口径给足长度
SECRET = "demo-secret-0123456789abcdef-0123456789abcdef"

def claims(sub="probe", scopes="records:read", exp_delta=3600, aud=AUDIENCE, iss=ISSUER):
    now = int(time.time())
    return {"iss": iss, "aud": aud, "sub": sub, "scope": scopes,
            "iat": now, "exp": now + exp_delta, "jti": "probe-1"}

good = jwt.encode(claims(), SECRET, algorithm="HS256")
print("HS256 encode/decode 往返:")
dec = jwt.decode(good, SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
print("  decode keys:", sorted(dec.keys()))
print("  scope 空格分隔(OAuth 口径):", dec["scope"].split(" "))

def b64url(raw: bytes) -> str:
    # base64url 去 padding——JWT 三段各自就是这个编码
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

def reencoded_payload(claims_dict: dict) -> str:
    # 真篡改样张：改 claim 后重编 payload 段但不重签——改动落在合法 base64url
    # 字母表内，能走到验签一步，才会触发 InvalidSignatureError
    return b64url(json.dumps(claims_dict).encode())

tamper_c = claims(); tamper_c["sub"] = "attacker"; tamper_c["scope"] = "records:read records:write"
tampered = good.split(".")[0] + "." + reencoded_payload(tamper_c) + "." + good.split(".")[2]

none_header = b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
alg_none = none_header + "." + reencoded_payload(claims()) + "."

negatives = []
expired = jwt.encode(claims(exp_delta=-3600), SECRET, algorithm="HS256")
try:
    jwt.decode(expired, SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
except jwt.InvalidTokenError as exc:
    negatives.append(("过期", type(exc).__name__))
try:
    jwt.decode(tampered, SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
except jwt.InvalidTokenError as exc:
    negatives.append(("篡改(改 sub/scope 不重签)", type(exc).__name__))
try:
    jwt.decode(jwt.encode(claims(aud="https://other.example"), SECRET, algorithm="HS256"),
               SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
except jwt.InvalidTokenError as exc:
    negatives.append(("错 aud", type(exc).__name__))
try:
    jwt.decode(jwt.encode(claims(iss="https://evil.example"), SECRET, algorithm="HS256"),
               SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
except jwt.InvalidTokenError as exc:
    negatives.append(("错 iss", type(exc).__name__))
try:
    jwt.decode(alg_none, SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER)
except jwt.InvalidTokenError as exc:
    negatives.append(("alg=none", type(exc).__name__))

print("HS256 拒绝面（每项异常类型，全部 InvalidTokenError 族）:")
for label, name in negatives:
    print(f"  {label}: {name}")
assert len(negatives) == 5, "五个拒绝用例应全部命中 InvalidTokenError 族"

print()
print("RS256（cryptography extra 实装面）:")
from cryptography.hazmat.primitives.asymmetric import rsa
private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
public_key = private_key.public_key()
rs = jwt.encode(claims(sub="rs-probe"), private_key, algorithm="RS256")
dec_rs = jwt.decode(rs, public_key, algorithms=["RS256"], audience=AUDIENCE, issuer=ISSUER)
print("  RS256 往返: sub =", dec_rs["sub"], "| 私钥签/公钥验, server 侧只持公钥")
try:
    jwt.decode(rs, SECRET, algorithms=["RS256"])  # 用 HS 对称密钥顶 RS 公钥
except Exception as exc:  # InvalidKeyError 不在 InvalidTokenError 族，宽捕只为读异常名
    print("  跨族密钥误验:", type(exc).__name__, "-", exc)
print("  get_unverified_header alg 白名单前置读法:", jwt.get_unverified_header(rs)["alg"])

print()
print("=== 4 结论（供 server_auth.py 选型）===")
print("R1 路线=SDK 原生: MCPServer(auth=AuthSettings(...), token_verifier=JwtTokenVerifier)——")
print("   BearerAuthBackend 在进入协议处理前调 verify_token, None 即 401;")
print("   required_scopes 路由级 403; 工具级 scope 用 get_access_token() 自查")
print("R2 PyJWT: decode(algorithms=[白名单], audience=, issuer=) 一把拒绝过期/篡改/错标/混淆")
print("R3 双算法: HS256 对称(演示快) + RS256 非对称(签发方持私钥, server 只持公钥)")
print("R4 密钥纪律: HS256 密钥 >=32 字节(RFC 7518 §3.2, PyJWT 实发告警)")
