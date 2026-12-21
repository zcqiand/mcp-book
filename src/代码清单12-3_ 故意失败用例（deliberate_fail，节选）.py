@server.tool()
def deliberate_fail(
    failure_class: Literal["not_found", "range_violation", "crash"],
    note: str = "",
) -> dict[str, object]:
    """故意失败用例：按 failure_class 可复现触发三档失败（演示/测试专用）。

    Args:
        failure_class: not_found=查无此件；range_violation=数值越界；
            crash=未预期异常（原始文本不上报给客户端）
        note: 附加说明，原样进错误负载或服务端日志
    """
    if failure_class == "not_found":
        # 预期失败第一档：业务层错误码，负载形态与真实工具一致
        raise ToolError(error_payload(
            "SAMPLE_NOT_FOUND",
            f"查无此件: {note or '（未附说明）'}",
            retryable=False,
            hint="这是故意失败用例，负载形态仅供对照",
        ))
    if failure_class == "range_violation":
        # 预期失败第二档：可重试的校验类失败
        raise ToolError(error_payload(
            "VALUE_OUT_OF_RANGE",
            "这是故意失败用例：越界读数",
            retryable=True,
            hint="这是故意失败用例，负载形态仅供对照",
        ))
    # crash 档不抛 ToolError：SDK 把未预期异常包装成 generic message
    # （原文留在 server 侧日志，不进 content——避免内部细节外泄）
    raise RuntimeError(f"内部状态损坏: {note or '（未附说明）'}")