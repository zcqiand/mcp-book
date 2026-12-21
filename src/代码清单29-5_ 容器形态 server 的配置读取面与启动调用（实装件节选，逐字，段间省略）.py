# 日志级别从环境变量读：部署清单里改配置不改代码，这是容器化配置面的最小样例。
# 取值缺省 INFO——.env.example 不给也照样起，清单声明与进程缺省双落点。
_LOG_LEVEL = os.environ.get("MCP_LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, _LOG_LEVEL, logging.INFO))
log = logging.getLogger("lab-query")

# ……（中略：三原语、工具注册与第 9 章逐字一致）……

    log.info("lab-query 容器形态启动：host=0.0.0.0 port=8290 log_level=%s", _LOG_LEVEL)
    server.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=8290,
        streamable_http_path="/mcp",
    )