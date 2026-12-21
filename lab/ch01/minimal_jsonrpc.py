# 协议基准 JSON-RPC 2.0
"""最小 JSON-RPC 手写件：单文件同时扮演 client 与 server 两个角色。

为什么手写而不用 SDK：MCP 的工具调用报文本质上就是 JSON-RPC 2.0 报文，
先徒手拆装一遍 request / response / notification 三种形态，
后续章节 SDK 的每层封装才有可对照的底稿。

运行方式（在随书仓根执行）：python lab/ch01/minimal_jsonrpc.py
本进程作为 client，内部以 --serve 参数再启动一个自身副本作为 server，
两端通过 stdin/stdout 管道按行收发 JSON——这正是 stdio 传输的最小雏形。
"""

import json
import subprocess
import sys

# 报文打印前缀：让 client 的 stdout 能直接读出「哪一行是谁发给谁」，回执即教学材料
CLIENT_TO_SERVER = "C->S "
SERVER_TO_CLIENT = "S->C "

PARSE_ERROR = -32700       # 非法 JSON：连 id 都解析不出来，只能回 id=null
INVALID_REQUEST = -32600   # JSON 合法但不符合报文结构（缺 jsonrpc/method 等）
METHOD_NOT_FOUND = -32601  # method 在 server 端没有对应实现


def build_request(request_id, method, params):
    # request 三要素 = id + method + params；id 是把响应和请求对上号的唯一凭据
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def build_notification(method, params):
    # notification 与 request 的唯一区别是没有 id：没有 id 就没有回执，发完即忘
    return {"jsonrpc": "2.0", "method": method, "params": params}


def send_message(pipe, message):
    # 传输与日志严格分离：server 端的 stdout 就是协议管道，多写一个日志字符都会污染报文流
    # （手写 stdio 传输最常见的第一个坑：print 和 pipe.write 混用同一缓冲区）
    line = json.dumps(message, ensure_ascii=False)
    pipe.write(line + "\n")
    # 管道写入是块缓冲的，不 flush 对端就收不到数据，client 会卡死在等响应上
    pipe.flush()
    return line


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


def main():
    # 同一份代码靠命令行参数切换角色：默认 client，--serve 时是 server
    if "--serve" in sys.argv[1:]:
        run_server()
    else:
        run_client()


if __name__ == "__main__":
    main()
