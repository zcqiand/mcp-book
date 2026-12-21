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