def stage3_multirev() -> None:
    """STAGE-3：同一 server 对两种 revision 流量的 capability 呈现差异。

    独有素材段：握手期（2025-11-25）initialize 与 2026-07-28
    server/discover 的 capabilities 同源不同形（get_capabilities 的
    era-honest 推导），差异点由实测读数给出，不凭记忆叙述。
    """
    print("=== STAGE-3 多 revision 对照（legacy 流量全程标注 2025-11-25）===")
    with httpx2.Client(timeout=10.0) as http:
        # 不带 MCP-Protocol-Version 头 + 握手期 protocolVersion：进入兼容路径
        # （ch10 实测分流口径），响应为 SSE 事件流
        resp = http.post(
            SERVER_URL,
            json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": LEGACY_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
                },
            },
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        assert resp.status_code == 200, "握手期 initialize 应 200"
        body = resp.text
        data_line = next(line for line in body.splitlines() if line.startswith("data: "))
        result = json.loads(data_line[len("data: "):])["result"]
        print(f"RAW-LEGACY-INIT> 判读: 握手期（{LEGACY_VERSION} revision 对照）initialize 200")
        print("RAW-LEGACY-INIT> protocolVersion:", result.get("protocolVersion"))
        print("RAW-LEGACY-INIT> serverInfo:", json.dumps(result.get("serverInfo"), ensure_ascii=False))
        print("RAW-LEGACY-INIT> capabilities:", json.dumps(result.get("capabilities"), ensure_ascii=False, sort_keys=True))
        legacy_caps = result["capabilities"]
        assert legacy_caps["tools"]["listChanged"] is False, (
            "握手期推导取 NotificationOptions 缺省，listChanged 应为 False"
        )
        assert legacy_caps["resources"]["subscribe"] is False, "握手期 resources.subscribe 缺省 False"
    print("RAW-LEGACY-INIT> 判读: 同一注册面，握手期清单 listChanged=False / subscribe=False")
    print("MULTIREV> 对照结论: modern 清单 listChanged=True（STAGE-1 读数），"
          "legacy 清单全 False——同一 server 两种 revision 两种能力呈现")