"""工具层错误码单一定义面（第 20 章示例）：把 ch17/18 工具层散落的错误码
收编成一张码表——常量 + 语义 + retryable + hint 模板 + 入档状态位。

为什么收编：ch17 的 SAMPLE_NOT_FOUND/DB_UNAVAILABLE/INVALID_ARGUMENT 与
ch18 的 CONSTRAINT_REJECTED/VERDICT_CONFLICT/VERDICT_RECORD_NOT_FOUND
各自手写字面量，码表漂移（打错一个字母）模型就只能按文本匹配兜底——
与「按码分支」的前提（ch12 实测：同类业务错误全仓一个 error_code）冲突。
单一定义面之后，工具体只引用常量，payload 的 retryable/hint 不再逐处手抄。

错误口径镜像（冻结 tag v0.1.6-20261210 实码 impl/errors.py，只读摘录）：
家族 HTTP 层契约是 ErrorResponse {code,message}（ApiError 基类 + 按子类映射
status_code，springboot GlobalExceptionHandler 镜像）；工具层没有 HTTP 状态码
语义，码表不设状态码位——条目为语义/retryable/hint/入档状态位四件，均与
HTTP status_code 无涉，message 走两层通道（isError=true
负载进 content 文本，ch12 实测形态）而不是 {code,message} 直接当响应体。

RECORD_ID_TAKEN 的状态位是第 18 章纪律的落地：该码在 ch18 工具体里
出现，但那一发没有独立实测读数（路径未在回执中断言），按「无实测读数
暂不进档」标注，何时补测何时翻状态。

依赖版本（version-lock.json 冻结口径）：python 3.11 标准库，零三方依赖。
运行方式：被 lab/ch20/tools_sample_query_log.py import，不单独运行；
自检走 lab/ch20/_work/ 下驱动脚本的逐路径断言。
"""

from __future__ import annotations

import json
from typing import Any

# ---- 入档状态位（第 18 章纪律：没实测过的码不许混进已验证集合）----
FILED = "filed"                # 有实测回执读数支撑（ch17/18 回执可查）
NOT_MEASURED = "not_measured"  # 无实测读数，暂不进档（待补测翻状态）

# ---- 码表：单一定义面（工具体禁再写字面量错误码）----
# hint 是给模型的纠正线索（ch17 口径：非法取值要给可恢复线索，不是抛引擎原文）；
# retryable=false 表示重试同参必然复现（业务态），true 表示稍后重试可能自愈（环境态）。
CODE_TABLE: dict[str, dict[str, Any]] = {
    "INVALID_ARGUMENT": {
        "semantics": "参数值域非法（schema 拦不住的规则在工具体内自查拦截）",
        "retryable": False,
        "hint": "按 message 中的取值范围修正参数后重发",
        "status": FILED,  # ch17 回执 CALL-7 断言
    },
    "SAMPLE_NOT_FOUND": {
        "semantics": "样品查无记录（含他人租户行按 miss 处理的隔离语义）",
        "retryable": False,
        "hint": "先用 list_samples 按关键字定位有效样品主键",
        "status": FILED,  # ch17 回执 CALL-6 断言
    },
    "DB_UNAVAILABLE": {
        "semantics": "数据库连接/查询失败（环境故障，pool_pre_ping 重连后仍不可达）",
        "retryable": True,
        "hint": "检查 DATABASE_URL 与数据库可达性后重试",
        "status": FILED,  # ch17 回执 CALL-8 + ch20 演练第二击双重断言
    },
    "CONSTRAINT_REJECTED": {
        "semantics": "写入被数据库约束拒绝（外键/唯一约束；实测证据为外键违约，见 ch18 回执 RUN-6），写入已零落库",
        "retryable": False,
        "hint": "对照 message 中的约束名修正写入数据后重发",
        "status": FILED,  # ch18 回执（约束拒写一发）
    },
    "VERDICT_CONFLICT": {
        "semantics": "已判定检测记录异值重复设置（温柔拒绝，不覆盖改判）",
        "retryable": False,
        "hint": "先读现有判定值；确需改判走改判流程，不允许直接覆盖",
        "status": FILED,  # ch18 回执（已判定异值一发）
    },
    "VERDICT_RECORD_NOT_FOUND": {
        "semantics": "判定目标检测记录不存在（判定路径的查无记录态）",
        "retryable": False,
        "hint": "确认 record_id 是否有效，或先创建检测记录",
        "status": FILED,  # ch18 回执（判定 miss 一发）
    },
    "RECORD_ID_TAKEN": {
        "semantics": "record_id 已被其他载荷占用（幂等键撞车拒绝分支：同键不同载荷，非重放；DB 层主键约束竞态走 CONSTRAINT_REJECTED）",
        "retryable": False,
        "hint": "换一个未占用的 record_id 重发",
        # 第 18 章纪律：码在 ch18 工具体里出现，无独立实测读数暂不进档；
        # ch21 撞车用例补上独立读数（同键不同载荷一发）后翻档
        "status": FILED,  # ch21 回执（撞车拒绝一发，同键不同载荷）
    },
}


def get_entry(error_code: str) -> dict[str, Any]:
    """按码取表项；查不到直接抛错——静默兜底会让码表漂移悄悄复活。"""
    entry = CODE_TABLE.get(error_code)
    if entry is None:
        raise KeyError(f"未登记的错误码: {error_code}（码表是单一定义面，禁用工具体自造码）")
    return entry


def error_payload(
    error_code: str,
    message: str,
    retryable: bool | None = None,
    hint: str | None = None,
    **extra: object,
) -> str:
    """结构化错误负载 → JSON 文本（ch17/18 同款两层通道口径）。

    两层通道：MCP 2.3.0 实测 isError=true 的结果不带 structuredContent，
    content 文本是模型唯一能读到的失败说明——所以 payload 只能是 JSON
    字符串进文本。retryable/hint 缺省时从码表取（不再逐处手抄），
    显式传参可覆盖（message 专属线索比模板更准时用）。
    """
    entry = get_entry(error_code)
    body = {
        "error_code": error_code,
        "message": message,
        "retryable": entry["retryable"] if retryable is None else retryable,
        "hint": entry["hint"] if hint is None else hint,
        **extra,
    }
    return json.dumps(body, ensure_ascii=False)
