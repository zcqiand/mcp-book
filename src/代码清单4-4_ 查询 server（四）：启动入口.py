if __name__ == "__main__":
    # 守卫的作用：本文件被 import（如测试复用数据常量）时不启动服务，
    # 只有作为脚本执行才进入服务循环。
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起（第 6 章展开）；
    # run() 阻塞运行，直到客户端断开连接。
    server.run(transport="stdio")