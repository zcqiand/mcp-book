def receive_response(server):
    raw_line = server.stdout.readline()
    if raw_line == "":
        # 读到 EOF 说明 server 在回包前就退出了，这是链路故障而不是正常流程
        sys.exit("server 在期待响应时提前退出（管道 EOF）")
    line = raw_line.rstrip("\n")
    print(SERVER_TO_CLIENT + line)
    return json.loads(line)


def run_client():
    # 启动自身副本当 server：[解释器, 本文件, --serve] 保证两端跑的是同一份协议实现
    server = subprocess.Popen(
        [sys.executable, __file__, "--serve"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )

    outcomes = {}

    # 报文 1：标准 request——发出后必须读一行响应
    sent = send_message(server.stdin, build_request(1, "echo", {"message": "hello, mcp"}))
    print(CLIENT_TO_SERVER + sent)
    outcomes[1] = receive_response(server)

    # 报文 2：故意请求不存在的 method——教学点是 error 分支长什么样
    sent = send_message(server.stdin, build_request(2, "unknown_tool", {}))
    print(CLIENT_TO_SERVER + sent)
    outcomes[2] = receive_response(server)

    # 报文 3：notification——发完不读响应，stdout 上少一行 S->C 就是「无回包」的证据
    sent = send_message(server.stdin, build_notification("log_event", {"event": "client_done"}))
    print(CLIENT_TO_SERVER + sent)

    server.stdin.close()  # 关闭 stdin 即向 server 发 EOF，server 读完后退出
    server.wait()

    # 收尾自检：result 与 error 两条分支各自核对，不符则非零退出（细节走 stderr，不污染回执）
    echo_result = outcomes[1].get("result")
    tool_error = outcomes[2].get("error", {})
    if echo_result != {"message": "hello, mcp"} or tool_error.get("code") != METHOD_NOT_FOUND or tool_error.get("message") != "Method not found":
        sys.exit("server 响应与预期不符：{}".format(outcomes))