    stage("STAGE-0 环境点验与容器路线申报")
    ok_all &= check("mcp 版本冻结口径", mcp_ver == "2.3.0", f"mcp=={mcp_ver}（spec revision {PROTOCOL_VERSION}）")
    check("容器路线申报一致", docker_path is None, f"shutil.which('docker')={docker_path}")
    # ……（中略）……
    stage("STAGE-1 等价构式：干净 venv 只装 Dockerfile 声明依赖集")
    ok_all &= check("等价 venv 安装声明集", r.returncode == 0, f"pip install {' '.join(declared)}")
        ok_all &= check("声明集对拍 freeze", hit, tok)
    # ……（中略）……
    stage("STAGE-2 容器形态起服与四发探针（等价 venv 解释器）")
        ok_all &= check("端口就绪", ready, f"127.0.0.1:{CONNECT_PORT}")
    # ……（中略）……
    stage("STAGE-3 静态契约对账：三件清单逐行机检")
    ok_all &= _static_contract_checks()
    stage("STAGE-4 端口释放与结论")
    ok_all &= check("端口已释放", released, f"127.0.0.1:{CONNECT_PORT} 不再监听")
    # ……（中略：端口释放轮询循环在此行之前，结论行在此行之后）……
    # ……（中略：以下两断言摘自 _static_contract_checks 函数体，文件位置在 STAGE-4 段之后）……
    ok &= check("env 三件套 key 集一致（.env.example == 进程读取面）", env_keys == proc_keys,
                f"keys={sorted(env_keys)} / 进程读取={sorted(proc_keys)}")
    ok &= check("端口依赖：8290 与在册占用零冲突", PORT not in OCCUPIED_PORTS,
                "在册：" + "、".join(map(str, OCCUPIED_PORTS)))