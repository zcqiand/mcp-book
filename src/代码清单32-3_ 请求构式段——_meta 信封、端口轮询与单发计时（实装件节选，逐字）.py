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