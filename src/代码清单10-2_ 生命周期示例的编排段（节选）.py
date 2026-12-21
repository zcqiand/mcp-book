# （编者注：节选自源文件。文件级常量与 client_checks 的函数体从略，
#  后者为 SDK client 的 tools/list 与 tools/call 检查，形态同 ch9。）

def run_orchestrate(port: int) -> int:
    """编排形态：启动 → 常驻 → 受控退出三段全循环。"""
    print("=== STAGE-1 启动：拉起服务形态子进程 ===")
    # 子进程日志落临时文件而非管道：管道缓冲写满会卡死读端，
    # 临时文件随时可读，跑完再取关停日志做验收证据
    log = tempfile.NamedTemporaryFile(
        "w", suffix=".log", delete=False, encoding="utf-8"
    )
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--serve", "--port", str(port)],
        stdout=log,
        stderr=subprocess.STDOUT,
        # CTRL_BREAK 只能发给进程组：必须以独立进程组拉起，
        # 否则 WinError 87（首跑实测）；venv 的 python.exe 是启动器壳，
        # 信号按进程组送达壳下的真实解释器进程（实测有效）
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    print(f"STAGE-1> 子进程 PID={proc.pid}，日志={log.name}")
    if not wait_for_port(True):
        proc.kill()
        log.close()
        print("FAIL> 端口 30s 未就绪")
        return 1
    print(f"STAGE-1> 端口 {PORT} 就绪")

    print("=== STAGE-2 常驻：SDK client 工具面检查 ===")
    asyncio.run(client_checks())

    print("=== STAGE-3 受控退出：CTRL_BREAK → 优雅关停 ===")
    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    exit_code = proc.wait(timeout=30)
    port_closed = wait_for_port(False, timeout_seconds=10.0)
    log.close()
    with open(log.name, encoding="utf-8") as f:
        log_text = f.read()
    os.unlink(log.name)
    # 关停验收不锁退出码数值（Windows 实测为 3），锁两条硬证据：
    # 优雅关停日志齐全 + 端口确认释放
    markers = [
        "Application startup complete",
        "Application shutdown complete",
        "Finished server process",
    ]
    for marker in markers:
        found = marker in log_text
        print(f"STAGE-3> 日志含「{marker}」: {found}")
        if not found:
            print("FAIL> 关停日志缺行")
            return 1
    print("STAGE-3> 子进程退出码:", exit_code, "（Windows 信号投递实测读数）")
    print("STAGE-3> 端口已释放:", port_closed)
    if not port_closed:
        return 1
    print("PASS> 启动 / 常驻 / 受控退出全循环通过")
    return 0