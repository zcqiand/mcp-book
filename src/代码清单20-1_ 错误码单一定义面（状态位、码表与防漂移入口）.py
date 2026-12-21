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