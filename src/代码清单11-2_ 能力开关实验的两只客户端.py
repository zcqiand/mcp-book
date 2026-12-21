async def group_a_declared() -> None:
    """组 A：客户端声明 elicitation capability——征求流程跑通、工具成功。"""
    async def answer_city(context, params):
        # 自动应答回调：生产里这一步是把征求渲染给用户；实验里固定作答
        print("ELICIT-CB> 收到征求:", params.message)
        from mcp.types import ElicitResult
        return ElicitResult(action="accept", content={"city": "广州"})

    # elicitation_callback 传入即声明能力（client/session.py
    # _build_capabilities 实锚：不传回调就不声明 elicitation）
    async with Client(SERVER_URL, elicitation_callback=answer_city) as client:
        result = await client.call_tool("arrange_visit", {"guest": "张三"})
        print("GROUP-A> tools/call arrange_visit isError:", result.is_error)
        print("GROUP-A> content[0].text:", result.content[0].text)
        print("GROUP-A> structuredContent:", json.dumps(result.structured_content, ensure_ascii=False))
        assert result.is_error is False
        assert result.content[0].text.find("广州") >= 0


async def group_b_missing() -> None:
    """组 B：客户端不声明 elicitation capability——同一工具即时失效。"""
    # 不传 elicitation_callback：SDK client 的能力信封里没有 elicitation，
    # server 端 resolver 门控直接拒绝，请求根本不会送到征求环节
    async with Client(SERVER_URL) as client:
        try:
            result = await client.call_tool("arrange_visit", {"guest": "张三"})
            print("GROUP-B> 意外成功 isError:", result.is_error)
            raise AssertionError("组 B 不应成功：未声明 elicitation 却通过了门控")
        except Exception as exc:
            code = getattr(exc, "code", None)
            message = str(exc)
            print("GROUP-B> 异常类型:", type(exc).__name__)
            print("GROUP-B> code:", code)
            print("GROUP-B> message:", message[:120])
            assert code == -32021, "缺失声明应得 -32021 MISSING_REQUIRED_CLIENT_CAPABILITY"
            assert "did not declare" in message