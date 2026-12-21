@server.tool()
def query_sample(sample_code: str) -> dict[str, object]:
    """按样品编号查询样品档案（演示数据）。

    编号不存在时返回结构化错误负载（error_code=SAMPLE_NOT_FOUND），
    hint 指向 list_samples。
    """
    record = SAMPLES.get(sample_code)
    if record is None:
        # 业务层预期失败：查无此件不是程序崩了，给模型可读的重试指引
        raise ToolError(error_payload(
            "SAMPLE_NOT_FOUND",
            f"样品编号不存在: {sample_code}",
            retryable=False,
            hint="先用 list_samples 取有效编号再查询",
        ))
    return record


@server.tool()
def submit_test_result(
    sample_code: str,
    measured_value: float,
    conclusion: Literal["合格", "不合格"],
) -> dict[str, object]:
    """登记样品检测结果（演示数据）。

    Args:
        sample_code: 样品编号，必须已入库
        measured_value: 测量值，须落在该样品的合法区间内
        conclusion: 检验结论，只允许「合格」或「不合格」
    """
    record = SAMPLES.get(sample_code)
    if record is None:
        # 与 query_sample 同码复用：同一类业务错误全仓一个 error_code，
        # 客户端才能按码分支而不是按 message 文本匹配
        raise ToolError(error_payload(
            "SAMPLE_NOT_FOUND",
            f"样品编号不存在: {sample_code}",
            retryable=False,
            hint="先用 list_samples 取有效编号再登记",
        ))
    lo, hi = record["range_min"], record["range_max"]
    if not lo <= measured_value <= hi:
        # 越界是「数据可能是真的，但按标准不收」的预期失败：retryable=true，
        # 把合法区间原样带回，模型据此自查是单位错位还是录入笔误
        raise ToolError(error_payload(
            "VALUE_OUT_OF_RANGE",
            f"测量值 {measured_value} 超出 {record['item']} 合法区间 [{lo}, {hi}]",
            retryable=True,
            hint="核对单位与数值后重试，或确认样品适用标准",
            expected_range=[lo, hi],
            received=measured_value,
        ))
    return {
        "status": "accepted",
        "sample_code": sample_code,
        "item": record["item"],
        "measured_value": measured_value,
        "conclusion": conclusion,
        "record_id": f"REC-NEW-{sample_code.split('-')[-1]}",
    }