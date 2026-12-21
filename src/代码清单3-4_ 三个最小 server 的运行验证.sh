# 前置：进入随书代码仓 mcp-book 根目录执行以下命令（需要 Python 3.10 及以上）
python -m venv .venv
.venv/Scripts/python.exe -m pip install mcp==2.3.0
# 依次以 stdio 子进程拉起三个最小 server，并回读 list 与 call/read/get 结果
.venv/Scripts/python.exe lab/ch03/smoke_test.py