# 日志器命名沿用家族习惯（getLogger(__name__)），工具层的根名收敛到
# "lab.ch20" 下，方便运维按前缀一刀切调级别
ROOT_LOGGER = "lab.ch20"

# 格式申报见模块 docstring；levelname 只出现 INFO/WARNING/ERROR 三档
FORMATTER = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)


def setup_tool_logger(log_file: str, level: int = logging.INFO) -> logging.Logger:
    """配置工具层根日志器：文件 + 控制台双 handler。

    为什么挂根名而不是各工具各自配：MCP server 一个进程一套现场，
    文件句柄只开一份；子模块 getLogger(__name__) 自动继承传播上来，
    每个工具文件里只需要 `log = logging.getLogger(__name__)` 一行。
    """
    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(level)
    # 幂等：重复 setup（驱动脚本二次拉起 server）不叠加 handler，
    # 否则同一条日志会按 handler 数翻倍写入
    if logger.handlers:
        return logger

    os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(FORMATTER)
    logger.addHandler(file_handler)

    # stderr 而非 stdout：stdout 是 stdio 传输的协议通道（见模块 docstring）
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(FORMATTER)
    logger.addHandler(console_handler)

    logger.propagate = False  # 别再冒泡到 root：root 若被第三方库配置过会重复输出
    return logger


def tool_call_entry(
    tool: str,
    tenant: str,
    elapsed_ms: float,
    result: str,
    error_code: str = "-",
    message: str = "",
) -> str:
    """结构化字段行（k=v 管道分隔）：字段名固定，值惰性填充。

    为什么收一个函数而不是各工具手拼：字段集合（时间/工具名/错误码/
    租户/耗时/结果态）是排障契约——演练第三击「顺着日志链路定位」
    依赖字段齐全（拿 tool 名圈范围、拿 error_code 分诊、拿 elapsed_ms
    判慢查、拿 db 自由消息定根因），字段漂移等于排障链路断链。
    """
    parts = [
        f"tool={tool}",
        f"tenant={tenant}",
        f"error_code={error_code}",
        f"elapsed_ms={elapsed_ms:.1f}",
        f"result={result}",
    ]
    if message:
        parts.append(message)
    return " ".join(parts)