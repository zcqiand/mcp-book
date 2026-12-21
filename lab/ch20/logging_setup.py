"""工具层日志接入（第 20 章示例）：Python logging 标准库，文件 + 控制台双 handler，
结构化字段 = 时间 / 工具名 / 错误码 / 租户 / 耗时 / 结果态。

家族口径镜像（冻结 tag v0.1.6-20261210 实码，只读摘录）：
- impl/auth_impl.py:57 —— 模块级 `log = logging.getLogger(__name__)`，
  全仓只有这一个日志使用点（其余 impl 模块零日志）；
- 调用形态全是惰性 %s（auth_impl.py:427/438/448，如
  `log.warning("menu snapshot fetch failed for user %s: %s", user_id, exc.message)`），
  禁 f-string 拼日志——字符串拼接在日志被过滤的场景白付成本；
- 层级只用 warning（降级不阻塞主流程就 warn，不 INFO 轰炸）；
- impl 层自身零 logging.basicConfig（格式交给宿主 uvicorn）——工具层没有
  宿主可托付，才在本文件自配 handler，这是与家族的唯一偏离，理由：MCP
  server 常驻进程的排障现场不在请求日志里，必须自留文件。

格式申报（一行一条记录，管道分隔 k=v，机器可 grep）：
    <asctime> | <levelname> | <name> | tool=<工具名> tenant=<租户> error_code=<码或-> elapsed_ms=<耗时> result=<ok|fail> <自由消息>
滚动策略申报：本章用 logging.FileHandler(append)——章级验证是单次短命
进程，文件量 KB 级，TimedRotatingFileHandler/RotatingFileHandler 的滚动
条件在这个量级永远不会触发，纯属引入第二个配置面；真实部署再按量级升级。

控制台 handler 指向 stderr 而不是 stdout：stdio 传输下 stdout 是 MCP 协议
报文通道（ch6 实测），任何 print/StreamHandler(stdout) 都会往协议流里掺
非 JSON 字节直接打挂客户端——日志永远走 stderr，这是工具层硬规则。

依赖版本（version-lock.json 冻结口径）：python 3.11 标准库，零三方依赖。
运行方式：被 lab/ch20/tools_sample_query_log.py import（server 进程入口
调 setup_tool_logger），不单独运行。
"""

from __future__ import annotations

import logging
import os
import sys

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
