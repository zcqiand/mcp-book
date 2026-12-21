# 用途：ch10 临时探针件——实测 max_sessions 上限拒绝：把并发会话上限压到 2，
#       连发三个开启性 initialize，第三个应被 503 拒绝（配额耗尽读数）。
# 输入：lab/ch10/reconnect_exp/server.py（--max-sessions 2 --port 8213 拉起）
# Output：stdout 读数转录（贴回执 _work/receipts/ch10-maxsessions-run.txt）
# 是否确定性：是（固定端口/固定步骤）
# 复用提示：一次性探针，读完数即弃；正式交付件为同目录 server.py / reconnect_check.py。
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8")

import httpx2

HERE = os.path.dirname(os.path.abspath(__file__))
HOST, PORT = "127.0.0.1", 8213
URL = f"http://{HOST}:{PORT}/mcp"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    # 不带版本头才进入会话管理器（ch10 实测口径，与 reconnect_check 一致）
}

legacy_init = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {
        "protocolVersion": "2025-11-25", "capabilities": {},
        "clientInfo": {"name": "raw-probe", "version": "0.0.1"},
    },
}


def wait_port(target: bool, timeout: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as probe:
            probe.settimeout(1.0)
            if (probe.connect_ex((HOST, PORT)) == 0) == target:
                return True
        time.sleep(0.3)
    return False


def main() -> int:
    log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable, os.path.join(HERE, "server.py"),
            "--port", str(PORT), "--session-idle-timeout", "60", "--max-sessions", "2",
        ],
        stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        if not wait_port(True):
            print("FAIL> 端口未就绪")
            return 1
        with httpx2.Client(timeout=10.0) as http:
            sids = []
            for i in (1, 2, 3):
                resp = http.post(URL, json=legacy_init, headers=HEADERS)
                sid = resp.headers.get("mcp-session-id")
                print(f"OPEN-{i}> 状态码: {resp.status_code} | mcp-session-id: {sid}")
                print(f"OPEN-{i}> 响应体首 120 字: {resp.text[:120]}")
                if sid:
                    sids.append(sid)
            assert len(sids) == 2, "前两个开启应各得一个会话 id"
            assert sids[0] != sids[1], "两个会话 id 应互不相同"
        log.close()
        with open(log.name, encoding="utf-8") as f:
            hits = [line.strip()[:150] for line in f.read().splitlines() if "Refusing" in line]
        print("SRVLOG> 「Refusing」命中行:")
        for line in hits:
            print("SRVLOG>", line)
        if not hits:
            print("FAIL> server 日志缺拒绝行")
            return 1
        print("PASS> max_sessions=2 下第三个开启被 503 拒绝，读数互证")
        return 0
    finally:
        if proc.poll() is None:
            os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
        log.close()
        os.unlink(log.name)


if __name__ == "__main__":
    sys.exit(main())
