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