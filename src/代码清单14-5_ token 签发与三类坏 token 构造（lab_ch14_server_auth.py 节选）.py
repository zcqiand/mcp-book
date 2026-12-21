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