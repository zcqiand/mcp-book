def main() -> int:
    parser = argparse.ArgumentParser(description="第 27 章 变更类 tools 实验（授权边界与审计留痕）")
    parser.add_argument("--serve", action="store_true", help="以服务形态常驻运行")
    parser.add_argument("--mode", choices=["vuln", "fixed"], default=None, help="服务形态：vuln=改造前 / fixed=堵漏面")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()
    if args.serve:
        if args.mode is None:
            print("FAIL> 服务形态必须指定 --mode vuln|fixed")
            return 2
        run_serve(args.mode, args.port if args.port is not None else (PORT_VULN if args.mode == "vuln" else PORT_FIXED))
        return 0
    if sys.platform != "win32":
        # 受控退出依赖 CTRL_BREAK 进程组语义，POSIX 请改发 SIGINT/SIGTERM
        print("FAIL> 编排形态仅支持 Windows（POSIX 改造点见文件头说明）")
        return 1
    return run_orchestrate()