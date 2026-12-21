# -*- coding: utf-8 -*-
"""报文捕获脚本：以裸管道客户端拉起 ch6 server，逐字记录一次完整工具调用的往返报文（第 8 章示例）。

用 subprocess 把 lab/ch06/server_stdio.py（第 6 章正件，只读复用、不复制不修改）
拉起为子进程，经 stdin/stdout 两条管道按「一行一条 JSON」收发报文，
每个方向每行报文带方向前缀（C->S / S->C）逐字写入捕获件并同步打印终端。

请求序列（ch008 探针实测确定的最小序列，见 _work/receipts/ch08-capture.txt）：
先 initialize 再 tools/list——跳过 initialize 直接 tools/list 会被 2.3.0 server
以 error -32602 拒绝，initialize 不是可省步骤而是受理前提；随后两个 tools/call
取真实工具的响应，最后一发对不存在的工具取 error response 作对照。

运行方式（在 mcp-book 仓根）：
.venv/Scripts/python.exe lab/ch08/capture_tools_call.py

依赖版本：mcp==2.3.0（协议基准 spec revision 2026-07-28，实测应答落 2025-11-25）
"""

import json
import queue
import subprocess
import sys
import threading
from pathlib import Path

# 显式 utf-8：Windows 控制台默认 GBK，报文里的中文（工具描述、实验室名）会被编码失败（ch1 判例）
sys.stdout.reconfigure(encoding="utf-8")

# 路径以本文件为锚反推：capture_tools_call.py 在 lab/ch08/ 下，
# 上两级即仓根——脚本从仓内任何工作目录运行都不会找错 server 与捕获件位置
REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_PATH = REPO_ROOT / "lab" / "ch06" / "server_stdio.py"
CAPTURE_FILE = Path(__file__).resolve().parent / "capture_notes" / "capture_round_trip.jsonl"

# 单发请求的响应等待上限：server 正常毫秒级应答，超 10 秒视为管道异常而非继续挂住
RESPONSE_TIMEOUT_SECONDS = 10.0

# 捕获缓冲：逐字累积，收尾一次性落盘，保证终端所见与文件所得完全一致
capture_lines: list[str] = []


def emit(direction: str, raw_line: str) -> None:
    """把一行报文带方向前缀写入缓冲并同步打印，终端与捕获件内容逐字一致。"""
    prefixed = f"{direction} {raw_line}"
    capture_lines.append(prefixed)
    print(prefixed, flush=True)


def spawn_server() -> subprocess.Popen:
    """拉起 ch6 正件为子进程；报文走两条默认管道，文本模式显式 utf-8。"""
    return subprocess.Popen(
        [sys.executable, str(SERVER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(REPO_ROOT),
        text=True,
        encoding="utf-8",
    )


def start_reader(proc: subprocess.Popen) -> queue.Queue:
    """stdout 单独开读线程喂队列：读行与等响应解耦，超时判定才有意义。

    若不加线程而直接在主线程 readline，server 一旦不应答，
    阻塞发生在 readline 内部，超时上限形同虚设。
    """
    line_queue: queue.Queue = queue.Queue()

    def pump() -> None:
        for raw in proc.stdout:
            line_queue.put(raw)
        line_queue.put(None)  # EOF 哨兵：server 退出后读循环能感知并报错

    threading.Thread(target=pump, daemon=True).start()
    return line_queue


def send_and_receive(proc: subprocess.Popen, line_queue: queue.Queue, request: dict) -> dict:
    """发一行请求，读行直到拿到 id 对上的响应；无 id 的 S->C 行是 notification，如实收录。

    返回前逐行过手：响应与通知都经 emit 落缓冲，捕获流保持出现顺序不重排。
    """
    raw = json.dumps(request, ensure_ascii=False)
    emit("C->S", raw)
    proc.stdin.write(raw + "\n")
    proc.stdin.flush()

    request_id = request["id"]
    while True:
        try:
            item = line_queue.get(timeout=RESPONSE_TIMEOUT_SECONDS)
        except queue.Empty:
            raise TimeoutError(
                f"id={request_id} 的请求在 {RESPONSE_TIMEOUT_SECONDS}s 内未收到响应"
            )
        if item is None:
            raise RuntimeError("server 关闭了 stdout，连接中断")
        line = item.rstrip("\n")
        message = json.loads(line)
        has_id = "id" in message
        emit("S->C", line)
        if has_id and message["id"] == request_id:
            return message
        if has_id:
            # id 对不上说明流错位（例如收到更早请求的迟到响应），
            # 此时继续等只会拿到错账，直接报错比静默对齐更安全
            raise RuntimeError(f"响应 id 失配：期望 {request_id}，收到 {message['id']}")


def main() -> None:
    proc = spawn_server()
    line_queue = start_reader(proc)
    # 请求 id 从 1 递增：每发请求不同 id，响应才能按 id 对上请求，
    # 这是 JSON-RPC 2.0 的对账约定，也是报文逐段解析的讲解素材
    next_id = 0

    def next_request(method: str, params: dict) -> dict:
        nonlocal next_id
        next_id += 1
        return {"jsonrpc": "2.0", "id": next_id, "method": method, "params": params}

    error_response = None
    echo_response = None
    echo_request = None
    try:
        # 第 1 发：initialize——探针实测的受理前提，protocolVersion 与 ch6 Inspector 读数同口径
        send_and_receive(
            proc,
            line_queue,
            next_request(
                "initialize",
                {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "capture-tools-call", "version": "0.0.0"},
                },
            ),
        )

        # 第 2 发：tools/list——工具枚举，报文里 inputSchema/outputSchema 的来源
        send_and_receive(proc, line_queue, next_request("tools/list", {}))

        # 第 3 发：tools/call echo_payload——请求 params.arguments 与响应
        # result.content/structuredContent 一进一出，正好做逐段解析的对照样本
        echo_request = next_request(
            "tools/call",
            {"name": "echo_payload", "arguments": {"payload": "hello-ch008"}},
        )
        echo_response = send_and_receive(proc, line_queue, echo_request)

        # 第 4 发：tools/call list_labs——取业务数据字段的读数（lab_id 等snake_case 的实证）
        send_and_receive(
            proc,
            line_queue,
            next_request("tools/call", {"name": "list_labs", "arguments": {}}),
        )

        # 第 5 发：对不存在的工具 tools/call——故意失败分支，
        # 拿 error response 的 code 与 message 原文，禁杜撰，实测是什么转录什么
        bad_request = next_request(
            "tools/call", {"name": "no_such_tool", "arguments": {}}
        )
        error_response = send_and_receive(proc, line_queue, bad_request)
    finally:
        # 关 stdin 让 server 感知断开退出；finally 保证中途异常也不会残留子进程
        proc.stdin.close()
        proc.wait(timeout=10)

    # 收尾落盘 + 汇总统计：读数回执所需的行数与 notification 计数在此一次算清
    CAPTURE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CAPTURE_FILE.write_text("\n".join(capture_lines) + "\n", encoding="utf-8", newline="\n")

    sent = sum(1 for line in capture_lines if line.startswith("C->S "))
    received = sum(1 for line in capture_lines if line.startswith("S->C "))
    # notification 判据：JSON-RPC 2.0 规定通知无 id 字段，据此逐行实测计数
    notifications = [
        line
        for line in capture_lines
        if line.startswith("S->C ") and "id" not in json.loads(line[5:])
    ]

    print(flush=True)
    print(f"STAT> 捕获件 {CAPTURE_FILE}")
    print(f"STAT> 共 {len(capture_lines)} 行：C->S {sent} 行 / S->C {received} 行")
    print(f"STAT> 无 id 的 S->C 行（notification）：{len(notifications)} 行")
    if notifications:
        for note_line in notifications:
            print(f"STAT> notification 逐字：{note_line}")
    else:
        print("STAT> 本轮捕获流中未出现 notification 报文")
    if echo_response is not None and "result" in echo_response:
        result = echo_response["result"]
        echo_text = result["content"][0]["text"]
        echo_structured = result["structuredContent"]["result"]
        print(f"STAT> echo_payload 回显：content[0].text={echo_text!r} / structuredContent.result={echo_structured!r}")
    if error_response is not None and "error" in error_response:
        err = error_response["error"]
        print(f"STAT> error response：id={error_response['id']} code={err['code']} message={err['message']!r} data={err.get('data')!r}")
    print(f"PASS> 捕获完成，exit_code=0")


if __name__ == "__main__":
    main()
