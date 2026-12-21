"""ch32 多 server 组合实测：单进程客户端 + 双 server 并跑回执（第 32 章实装件）。

用途:
    同一客户端进程内建立两条独立 streamable-http 连接——
    连接 A 连 lab/ch26 身份查询 server（fixed 模式）调 query_users；
    连接 B 连 lab/ch28 工具运维健康 server 调 run_health_check。
    两条连接各自独立握手（tools/list 自举）、各自独立调用、各自计时，
    产出本章正文「双项目 server 组合运行」唯一事实源回执。
    全部读数为真实实测，禁预估。

启动方式（在 mcp-book 仓根，本文件自动拉起两 server 并受控收尾）:
    .venv/Scripts/python.exe lab/ch32/combo_client.py

端口约定:
    identity fixed → 8320（被占用则顺延 8322）
    tools_ops_health → 8321（被占用则顺延 8323）
    顺延事实写入回执；实际占用端口均经 connect_ex 实测后确定。

被组合对象（零拷贝零改动，子进程原样拉起盘上实码）:
    lab/ch26/identity_query_server.py --serve --mode fixed --port N
    lab/ch28/tools_ops_health.py --serve --port N

Output:
    回执   = output/xr-know-027/_work/receipts/ch32-combo-receipt.txt
    退出码 : 0=双连接建立+双工具调用成功+双端口释放；1=任一失败

运行环境（与 ch31 bench 同一冻结口径）:
    本仓 .venv（python 3.10.11 / mcp==2.3.0 / spec 2026-07-28），
    HTTP 客户端走 httpx2（httpx 改名包 2.14.0，ch28 先例），零新增依赖。
    连接构式沿 ch26 编排形态与 ch31 bench 的裸 JSON-RPC modern 口径
    （params._meta 信封 + MCP-Protocol-Version / MCP-Method 头）。

实测日: 2026-12-21
"""