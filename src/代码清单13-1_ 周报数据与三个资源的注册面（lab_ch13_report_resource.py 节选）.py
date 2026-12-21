# 演示数据：作者手工周报的真实样例结构（数值为演示数据，非真实经营数据）。
# 改造前这份表只存在于作者的本子里，每周要人肉复制进对话；改造后它成为
# server 侧可寻址数据，应用编排上下文时按 URI 读取。
WEEKLY_REPORTS = {
    "2026-W50": "本周收到样品 42 件，完成检测 35 件，合格率 96.9%，积压 7 件。",
    "2026-W51": "本周收到样品 38 件，完成检测 41 件，合格率 98.1%，积压 4 件。",
}

# 周报的 URI 全部挂在一个稳定模板下：这是「数据可寻址」的关键——
# 客户端只要记住一个模式，未来任何一周的周报都能按模式直读，
# 不需要每来一份新数据就重新问一遍「你都有哪些资源」
WEEKLY_URI_TEMPLATE = "reports://weekly/{week_id}"


@server.resource("reports://weekly/latest", name="latest-weekly", mime_type="text/plain")
def latest_weekly() -> str:
    """最新一周周报。"""
    # 固定指向字典最后一个键：演示数据按周序插入，latest 语义由数据序保证
    return WEEKLY_REPORTS[max(WEEKLY_REPORTS)]


@server.resource("reports://weekly-index", name="weekly-index", mime_type="application/json")
def weekly_index() -> str:
    """全部可用周报的编号索引。"""
    # 返回 JSON 字符串而非 dict：SDK 会把 dict 转 JSON 文本装进 text 字段，
    # 显式序列化让 mime_type=application/json 的承诺与内容形态一致
    return json.dumps({"weeks": sorted(WEEKLY_REPORTS)}, ensure_ascii=False)


@server.resource(WEEKLY_URI_TEMPLATE, mime_type="text/plain")
def weekly_by_id(week_id: str) -> str:
    """按周编号读取任意一期周报。"""
    # 业务无数据不等于协议错误：模板匹配成功就是一次成功读取，
    # 「周报不存在」作为提示文本返回（协议层错误语义留给协议层）
    return WEEKLY_REPORTS.get(week_id, f"周报 {week_id} 不存在")