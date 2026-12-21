        # --- STAGE-1 拉起两 server（子进程原样跑盘上实码）---
        emit("=== STAGE-1 拉起两 server ===")
        for label, script, args in (
            ("identity-fixed", CH26_SERVER, ["--serve", "--mode", "fixed", "--port", str(port_id)]),
            ("tools-ops-health", CH28_SERVER, ["--serve", "--port", str(port_ops)]),
        ):
            log = tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8")
            logs.append(log)
            proc = subprocess.Popen(
                [sys.executable, str(script), *args],
                stdout=log, stderr=subprocess.STDOUT,
                cwd=str(REPO_ROOT),
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            procs.append(proc)
            emit(f"launch> {label}: pid={proc.pid} script={script.name} args={' '.join(args)}")
        ok_id = wait_for_port(True, port_id)
        ok_ops = wait_for_port(True, port_ops)
        emit(f"ready> identity fixed 端口 {port_id} 就绪: {ok_id}")
        emit(f"ready> tools_ops_health 端口 {port_ops} 就绪: {ok_ops}")
        if not ok_id:
            fail(f"identity fixed 端口 {port_id} 30s 未就绪")
        if not ok_ops:
            fail(f"tools_ops_health 端口 {port_ops} 30s 未就绪")
        emit("")