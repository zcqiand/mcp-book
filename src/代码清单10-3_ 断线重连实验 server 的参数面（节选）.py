# （编者注：节选自源文件。文件头 docstring 与工具 docstring 为本章改写件；
#  演示数据 LABS/TEST_RECORDS、MAX_LIMIT 与工具名、参数、函数逻辑与
#  第 9 章 server_http.py 一致，演示数据与工具注册段从略。）

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="第 10 章断线重连实验 server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8211)
    # 实验默认 6 秒：空闲超时必须压到秒级，重连实验才能在回执里
    # 实测「超时会话 404」；生产默认 1800 秒（清单 9-2 实锚值）
    parser.add_argument("--session-idle-timeout", type=float, default=6.0)
    # 上限默认沿用 SDK 默认 10000；并发上限实验（_work_ 探针件）用
    # --max-sessions 2 压到 2 来实测 503 拒绝
    parser.add_argument("--max-sessions", type=int, default=10000)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    # 传输参数面逐字对应 run_streamable_http_async 的 keyword-only
    # 形参（清单 9-2 实锚）；本例只覆盖与实验相关的三个
    server.run(
        transport="streamable-http",
        host=args.host,
        port=args.port,
        streamable_http_path="/mcp",
        session_idle_timeout=args.session_idle_timeout,
        max_sessions=args.max_sessions,
    )