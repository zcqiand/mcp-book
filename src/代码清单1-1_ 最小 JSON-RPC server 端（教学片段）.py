def run_server():
    # Windows 下管道默认走 locale 编码（GBK），两端显式统一成 utf-8 才能跨平台一致
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

    # 逐行读取 stdin；循环在 client 关闭管道（EOF）后自然结束，server 随之退出
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue  # 空行不是报文，直接跳过
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            # 解析失败时连 id 都拿不到，按约定回 id=null 的 parse error
            send_message(sys.stdout, {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": PARSE_ERROR, "message": "Parse error"},
            })
            continue
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            # 结构不达标属于另一类错误，与「根本不是 JSON」的 parse error 分开报
            fallback_id = message.get("id") if isinstance(message, dict) else None
            send_message(sys.stdout, {
                "jsonrpc": "2.0",
                "id": fallback_id,
                "error": {"code": INVALID_REQUEST, "message": "Invalid Request"},
            })
            continue
        if "id" not in message:
            continue  # notification 没有 id、不要求回包：这里「不回」就是协议行为本身
        if message["method"] == "echo":
            # echo 把 params 原样回给 client，证明 server 真的读到了参数
            send_message(sys.stdout, {
                "jsonrpc": "2.0",
                "id": message["id"],
                "result": message.get("params"),
            })
        else:
            # 未注册的 method 统一回 method not found，error 对象必须带 code + message
            send_message(sys.stdout, {
                "jsonrpc": "2.0",
                "id": message["id"],
                "error": {"code": METHOD_NOT_FOUND, "message": "Method not found"},
            })