def print_messages(label: str, result) -> None:
    """展开后 messages 全文逐字打印：对照读数只认全文，不截断不转写。"""
    for index, message in enumerate(result.messages):
        print(f"{label}> messages[{index}].role: {message.role}")
        print(f"{label}> messages[{index}].content:")
        print(message.content.text)

# （中略：STAGE-1/3/4/5 与启动、受控退出、编排主体未录，只录 STAGE-2 展开对照段）

async def stage2_expand(client: Client) -> None:
    """STAGE-2：三模板展开读数，展开前后逐字对照。"""
    print("=== STAGE-2 三模板展开读数：原文 vs 展开后 messages 全文 ===")

    note = "帮我把这次抗压试验结果登记了，样品编号 S-2026-0101-01"
    print("BEFORE-CALL> 一句话需求原文:", note)
    result = await client.get_prompt("register_brief", {"request_note": note})
    print_messages("AFTER-EXPAND", result)
    text = result.messages[0].content.text
    assert result.messages[0].role == "user", "裸字符串应包装成单条 user 消息"
    # 字段词面与域业务语境逐字对齐：六个可更新字段名 + 编号形态 + 400 前置
    for token in (*_UPDATE_FIELDS, "TR-<uuid4>", "400 前置"):
        assert token in text, f"展开文本缺域词面: {token}"
    print("AFTER-EXPAND> 判读: 一句话需求展开成七项备料指令，"
          "字段名与判定口径逐字取自 test_records_impl.py")

    result = await client.get_prompt(
        "record_review", {"record_id": "TR-5c93b0d7-1a48-4f62-b3e8-2d91f6c04e57"}
    )
    print_messages("AFTER-REVIEW", result)
    text = result.messages[0].content.text
    for token in ("他人租户行 miss → 404", "None 字段跳过", "sample_id 不在更新列"):
        assert token in text, f"评审指令缺域词面: {token}"
    print("AFTER-REVIEW> 判读: 评审四项核对顺序固定，miss 语义与更新口径进指令")

    result = await client.get_prompt(
        "verdict_recheck", {"record_id": "TR-2f8a1c4e-6b30-4d7a-9e15-8c04b7d92a10"}
    )
    print_messages("AFTER-RECHECK", result)
    roles = [m.role for m in result.messages]
    assert roles == ["user", "assistant"], f"多消息模板应保持 user/assistant 序: {roles}"
    assert "只改 verdict + updatedAt" in result.messages[1].content.text
    assert "verdict 将被置 null" in result.messages[1].content.text
    print("AFTER-RECHECK> 判读: 返回列表逐条成 message，role 可指定——"
          "对话式模板一次成段，改判口径（verdict 置 null 边界）进 assistant 框架")