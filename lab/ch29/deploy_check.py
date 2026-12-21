"""第 29 章部署清单编排验证（非书稿代码清单）：等价构式实测 + 静态契约对账。

五段编排（沿随书仓 STAGE-0..4 惯例），产出回执 _work/receipts/ch29-deploy-run.txt：
- STAGE-0 环境点验：python/mcp 版本冻结口径核对 + 容器路线申报（本机无 docker）。
- STAGE-1 等价构式：建干净 venv（只装 Dockerfile RUN 声明的依赖集），
  pip freeze 对拍声明集——安装解析同源，容器内安装内容一致性由此传递
  （本轮无容器运行时，镜像面读数留待有容器的环境补测）。
- STAGE-2 容器形态起服+探针：用等价 venv 的 python 以容器形态参数
  （host=0.0.0.0, port=8290）拉起 server_container.py，SDK client 四发探针
  （tools/list / list_labs / get_test_records / 故意失败一发）+ 网卡面连通证据
  （本机局域网 IP 直连 8290，验证 0.0.0.0 绑定的容器外可达前提）。
- STAGE-3 静态契约对账：Dockerfile / docker-compose.yml / .env.example 三件
  逐行机检（Dockerfile 基底/EXPOSE/CMD 指向/RUN 冻结口径与层外补装禁令、
  compose ports 同值、env 三件套 key 集一致、端口 8290 与在册占用零冲突）。
- STAGE-4 端口释放核对 + 结论行。

运行方式（在 mcp-book 仓根，用仓根 .venv 的 python 执行）：
    .venv/Scripts/python.exe lab/ch29/deploy_check.py
退出码 0=全部通过，1=任一断言失败。
"""

import json
import re
import shutil
import socket
import subprocess
import sys
import time
import venv
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

LAB_DIR = Path(__file__).resolve().parent          # lab/ch29
MCP_ROOT = LAB_DIR.parents[1]                       # mcp-book 仓根
BASE = MCP_ROOT.parents[1]                          # output/xr-know-027
RECEIPT = BASE / "_work" / "receipts" / "ch29-deploy-run.txt"
VERIFY_DIR = BASE / "chapters" / "_work" / "verify-ch029"
CLEAN_VENV = VERIFY_DIR / ".venv"

HOST, PORT = "0.0.0.0", 8290
CONNECT_PORT = 8290
SERVER_URL = f"http://127.0.0.1:{CONNECT_PORT}/mcp"
PROTOCOL_VERSION = "2026-07-28"
OCCUPIED_PORTS = [8210, 8211, 8216, 8230, 8250, 8251, 8260, 8261, 8270, 8271, 8280, 5107, 5108, 5207]

_receipt_lines: list[str] = []


def emit(line: str = "") -> None:
    print(line)
    _receipt_lines.append(line)


def stage(title: str) -> None:
    emit("")
    emit(f"===== {title} =====")


def check(label: str, ok: bool, detail: str = "") -> bool:
    emit(f"{'PASS>' if ok else 'FAIL>'} {label}{('：' + detail) if detail else ''}")
    return ok


def main() -> int:
    ok_all = True
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)

    stage("STAGE-0 环境点验与容器路线申报")
    import importlib.metadata
    mcp_ver = importlib.metadata.version("mcp")
    emit(f"python> {sys.version.split()[0]}（mcp-book 仓根 .venv）")
    ok_all &= check("mcp 版本冻结口径", mcp_ver == "2.3.0", f"mcp=={mcp_ver}（spec revision {PROTOCOL_VERSION}）")
    docker_path = shutil.which("docker")
    emit("DECL> 容器路线申报：本机无容器运行时（docker 命令不可用），"
         "镜像构建/容器起服未实测，全章零容器量化数字；"
         "等价构式=干净 venv 只装 Dockerfile 声明依赖集，安装解析同源。")
    check("容器路线申报一致", docker_path is None, f"shutil.which('docker')={docker_path}")

    stage("STAGE-1 等价构式：干净 venv 只装 Dockerfile 声明依赖集")
    dockerfile_text = (LAB_DIR / "Dockerfile").read_text(encoding="utf-8")
    run_line = next(ln for ln in dockerfile_text.split("\n") if ln.startswith("RUN pip install"))
    declared = [tok for tok in run_line.replace("RUN pip install --no-cache-dir", "").split() if tok]
    emit(f"PARSED> Dockerfile 依赖声明：{' '.join(declared)}")
    if not CLEAN_VENV.exists():
        # 基座选 3.11（anaconda3 3.11.7）：与 Dockerfile FROM python:3.11-slim 同主版本，
        # 等价构式的安装解析对拍才在同版本前提下成立（仓根 .venv 是 3.10，不入等价面）。
        base_python = Path(r"C:\ProgramData\anaconda3\python.exe")
        subprocess.run([str(base_python), "-m", "venv", str(CLEAN_VENV)], check=True, timeout=300)
    venv_python = str(CLEAN_VENV / "Scripts" / "python.exe")
    base_ver = subprocess.run([venv_python, "-c", "import sys;print(sys.version.split()[0])"],
                              capture_output=True, text=True, timeout=60).stdout.strip()
    emit(f"VENV> 等价 venv 基座 python {base_ver}（与 Dockerfile python:3.11-slim 同主版本）")
    pip_env = {k: v for k, v in __import__("os").environ.items()
               if k.upper() not in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")}
    r = subprocess.run([venv_python, "-m", "pip", "install", "--quiet", *declared],
                       capture_output=True, text=True, env=pip_env, timeout=600)
    ok_all &= check("等价 venv 安装声明集", r.returncode == 0, f"pip install {' '.join(declared)}")
    freeze = subprocess.run([venv_python, "-m", "pip", "freeze"], capture_output=True, text=True, timeout=120)
    freeze_lines = [ln.strip().lower() for ln in freeze.stdout.split("\n") if ln.strip()]
    emit(f"FREEZE> 等价 venv 安装 {len(freeze_lines)} 包，mcp 面实录："
         + " / ".join(ln for ln in freeze_lines if ln.startswith(("mcp", "mcp-types", "httpx2", "uvicorn", "starlette", "sse-starlette", "pydantic=="))))
    for tok in declared:
        name, _, ver = tok.partition("==")
        hit = any(ln.split("==")[0] == name and (not ver or ln.endswith("==" + ver))
                  for ln in freeze_lines)
        ok_all &= check("声明集对拍 freeze", hit, tok)

    stage("STAGE-2 容器形态起服与四发探针（等价 venv 解释器）")
    proc = subprocess.Popen(
        [venv_python, str(LAB_DIR / "server_container.py")],
        cwd=str(MCP_ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
    )
    # stdout 管道必须持续排空：uvicorn 访问日志+SDK 日志持续写入，管道缓冲写满后
    # server 进程会阻塞在 stdout 写入上，事件循环停摆，tools/call 响应永远发不出
    # ——表现为客户端 Request 'tools/call' timed out（2026-12-18 判例）。
    # 旁路收集不入回执（工具层预期异常栈含 Traceback 词面，回执 FORBIDDEN）。
    server_out: list[str] = []
    import threading
    threading.Thread(
        target=lambda: server_out.extend(iter(proc.stdout.readline, "")), daemon=True
    ).start()
    try:
        deadline = time.monotonic() + 30
        ready = False
        while time.monotonic() < deadline:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(1.0)
                if s.connect_ex(("127.0.0.1", CONNECT_PORT)) == 0:
                    ready = True
                    break
            time.sleep(0.5)
        ok_all &= check("端口就绪", ready, f"127.0.0.1:{CONNECT_PORT}")
        emit(f"BOOT> server_container.py 已按容器形态参数拉起（host={HOST} port={PORT}，等价 venv python）")

        # 网卡面连通证据：本机局域网 IP 直连（127.0.0.1 之外的第二地址），
        # 只有绑定 0.0.0.0 才可能通——容器外可达前提的直接证据。
        lan_ip = _lan_ip()
        if lan_ip:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(3.0)
                reachable = s.connect_ex((lan_ip, CONNECT_PORT)) == 0
            ok_all &= check("0.0.0.0 绑定面连通（局域网 IP）", reachable, f"{lan_ip}:{CONNECT_PORT}")
        else:
            emit("SKIP> 局域网 IP 不可得（单机网络面），0.0.0.0 绑定以代码面 bind 参数为准")

        try:
            ok_all &= _run_sdk_probes()
        except BaseException as exc:  # 探针异常也入回执：结论行与回执同源，禁静默吞异常
            deepest = exc
            # 3.10 无 ExceptionGroup 类型名，按 duck-typing 拆包取首个子异常
            while hasattr(deepest, "exceptions") and getattr(deepest, "exceptions", None):
                deepest = deepest.exceptions[0]
            emit(f"FAIL> SDK 探针异常：{type(deepest).__name__}: {deepest}")
            emit(f"NOTE> server 侧输出已旁路收集 {len(server_out)} 行"
                 f"（含预期内的工具层异常栈，不入回执，见 server-side 旁路日志）")
            ok_all = False
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        emit(f"EXIT> server 进程退出码 {proc.returncode}"
             "（Windows terminate 面；容器内 SIGTERM 优雅退出未实测，容器路线申报覆盖）")
        # server 侧输出旁路落盘（调试面，非回执面；含预期内工具层异常栈）
        side_log = RECEIPT.parent / "ch29-server-side.log"
        side_log.write_text("".join(server_out), encoding="utf-8")

    stage("STAGE-3 静态契约对账：三件清单逐行机检")
    ok_all &= _static_contract_checks()

    stage("STAGE-4 端口释放与结论")
    # Windows terminate 后端口释放有滞后（TIME_WAIT/进程退净），轮询等待而非单查。
    released = False
    for _ in range(20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", CONNECT_PORT)) != 0:
                released = True
                break
        time.sleep(0.5)
    ok_all &= check("端口已释放", released, f"127.0.0.1:{CONNECT_PORT} 不再监听")
    emit("")
    emit(f"CONCLUSION> ch29-deploy {'PASS' if ok_all else 'FAIL'}：等价构式+四发探针+静态契约三件套；"
         "容器路线申报在案（无容器运行时，镜像面零量化数字，留待有容器环境补测）。")

    RECEIPT.write_text("\n".join(_receipt_lines) + "\n", encoding="utf-8")
    print(f"\nreceipt> {RECEIPT}")
    return 0 if ok_all else 1


def _lan_ip() -> str | None:
    """取本机局域网 IP（UDP connect 技巧，零流量）；失败返回 None。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def _run_sdk_probes() -> bool:
    """SDK client 四发：tools/list + 三发 tools/call（含故意失败一发）。

    read_timeout_seconds 放宽到 30s：json_response=False 的响应默认走
    SSE 延迟提交窗口（15s），SDK 默认读超时在冷启动首轮偶发 ReadTimeout。
    """
    import asyncio
    from mcp import Client

    async def run() -> bool:
        ok = True
        # read_timeout_seconds 单位=秒（float）：默认值偏短，SSE 延迟提交窗口 15s
        # 下冷启动首轮偶发 ReadTimeout，放宽到 30s。
        async with Client(SERVER_URL, read_timeout_seconds=30.0) as client:
            tools = await client.list_tools()
            ok &= check("SDK tools/list", len(tools.tools) == 2,
                        "共 2 工具：" + "、".join(t.name for t in tools.tools))
            labs = await client.call_tool("list_labs", {})
            ok &= check("SDK tools/call list_labs", labs.is_error is False
                        and len(labs.structured_content["result"]) == 3,
                        "3 座实验室全返回")
            recs = await client.call_tool("get_test_records", {"lab_name": "检测一室", "limit": 2})
            ok &= check("SDK tools/call get_test_records", recs.is_error is False
                        and len(recs.structured_content["result"]) == 2, "limit=2 截断生效")
            bad = await client.call_tool("get_test_records", {"lab_name": "不存在的实验室"})
            ok &= check("SDK 故意失败一发（未知实验室名）", bad.is_error is True,
                        "工具层错误走 isError：" + bad.content[0].text[:60])
        emit("PASS> 四发探针全通过" if ok else "FAIL> 探针存在失败项")
        return ok

    return asyncio.run(run())


def _static_contract_checks() -> bool:
    """Dockerfile / compose / .env.example 三件静态机检 + 端口依赖核对。"""
    ok = True
    dockerfile_text = (LAB_DIR / "Dockerfile").read_text(encoding="utf-8")
    compose_text = (LAB_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    env_text = (LAB_DIR / ".env.example").read_text(encoding="utf-8")
    server_text = (LAB_DIR / "server_container.py").read_text(encoding="utf-8")

    ok &= check("Dockerfile 基底 python:3.11-slim", "FROM python:3.11-slim" in dockerfile_text)
    ok &= check("Dockerfile EXPOSE 8290", "EXPOSE 8290" in dockerfile_text)
    ok &= check("Dockerfile CMD 指向 server_container.py",
                re.search(r'CMD \["python", "server_container.py"\]', dockerfile_text) is not None)
    ok &= check("Dockerfile RUN 声明 mcp==2.3.0（冻结口径）",
                "pip install --no-cache-dir mcp==2.3.0" in dockerfile_text)
    ok &= check("Dockerfile 层外补装禁令（RUN 行唯一）",
                len([ln for ln in dockerfile_text.split("\n") if ln.startswith("RUN ")]) == 1)

    ok &= check("compose ports 宿主:容器同值 8290:8290", '"8290:8290"' in compose_text)
    ok &= check("compose env_file 指向 .env", "env_file:" in compose_text and "- .env" in compose_text)
    ok &= check("compose healthcheck TCP 探活（镜像内 python）",
                "socket.create_connection" in compose_text and "python" in compose_text)
    ok &= check("compose restart 策略 unless-stopped", "unless-stopped" in compose_text)
    dockerfile_ref = re.search(r"dockerfile:\s*(\S+)", compose_text)
    ok &= check("compose build.dockerfile 路径在盘",
                dockerfile_ref is not None and (MCP_ROOT / dockerfile_ref.group(1)).exists(),
                dockerfile_ref.group(1) if dockerfile_ref else "未找到")

    env_keys = {ln.split("=", 1)[0].strip() for ln in env_text.split("\n")
                if ln.strip() and not ln.strip().startswith("#") and "=" in ln}
    proc_keys = set(re.findall(r'os\.environ\.get\("(\w+)"', server_text))
    ok &= check("env 三件套 key 集一致（.env.example == 进程读取面）", env_keys == proc_keys,
                f"keys={sorted(env_keys)} / 进程读取={sorted(proc_keys)}")

    ok &= check("端口依赖：8290 与在册占用零冲突", PORT not in OCCUPIED_PORTS,
                "在册：" + "、".join(map(str, OCCUPIED_PORTS)))
    return ok


if __name__ == "__main__":
    raise SystemExit(main())
