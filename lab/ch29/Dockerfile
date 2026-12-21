# lab/ch29 — 实验室检测记录查询 server 容器形态（第 29 章实装件）
#
# 形态对齐冻结仓家族 Dockerfile（saas-identity-platform-fastapi @ v0.1.9-20261102）：
# python:3.11-slim 基底 + 单阶段直装 + CMD 钉端口。
# 差异一处：随书仓教学面把日志级别开放给部署清单（ENV MCP_LOG_LEVEL），
# 冻结仓 X07 契约则把 5107 固定在 CMD 里——防呆优先，不留给环境变量兜底。
#
# 受控声明：本镜像只装 mcp==2.3.0（冻结口径）与其传递依赖，演示数据内置内存，
# 无数据库依赖、无外部可达面（ports 由 compose 决定）。
FROM python:3.11-slim

WORKDIR /app

ENV MCP_LOG_LEVEL=INFO

COPY lab/ch29/server_container.py ./server_container.py

# 依赖声明集中一行：装什么镜像里就有什么，禁止在该层之外补装——
# 层外补装是暗知识：声明面之外装进镜像的东西，重建即丢。
RUN pip install --no-cache-dir mcp==2.3.0

EXPOSE 8290

# 前台进程直起：uvicorn 由 mcp SDK 的 run() 内部拉起，容器 1 号进程是 python。
# 停止信号面（SIGTERM 是否优雅退出）属容器运行时行为，本轮无容器环境未实测，
# 不在本清单申报范围（容器路线申报见 server_container.py 文件头）。
CMD ["python", "server_container.py"]
