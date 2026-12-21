@server.tool()
def get_test_records(lab_name: str, limit: int = 10) -> list[dict[str, str]]:
    """按实验室名查询检测记录（演示数据），最多返回 limit 条。

    lab_name 必须是 list_labs 返回清单中的实验室名；
    limit 取值范围为 1-50，超出范围视为调用方参数错误。
    """
    # 参数校验先于查询：非法入参直接报错，而不是返回空列表伪装成功——
    # 「查错了名字」和「确实没有记录」对调用方是两种不同的信号。
    # 用集合而非列表做成员判断：O(1) 查找，且不依赖 LABS 的排列顺序。
    valid_names = {lab["lab_name"] for lab in LABS}
    if lab_name not in valid_names:
        # 错误消息里用 sorted() 给出确定顺序的合法值，便于客户端对照重试
        raise ValueError(
            f"未知实验室名: {lab_name}，请改用 list_labs 返回的名称之一: {sorted(valid_names)}"
        )
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit 超出合法区间 1-{MAX_LIMIT}: {limit}")
    # 先过滤后截断：limit 作用于匹配结果而非全表，语义与 SQL 的 LIMIT 一致
    matched = [record for record in TEST_RECORDS if record["lab_name"] == lab_name]
    return matched[:limit]