"""临时探针（_work_ 纪律，非书稿交付件）：in-process 验证 capability 门控两向行为。

输入：无（自建 in-process MCPServer）
Output：stdout 读数——
  组 B（客户端不声明 elicitation capability）→ tools/call 期望 -32021
  组 A（客户端声明 elicitation capability）→ tools/call 期望经 InputRequired 多轮后成功
是否确定性：是（无网络、无外部状态）
复用提示：一次性验证行为面，读数入回执后即可删；正式实验件为 capability_exp.py
"""

import asyncio
import sys
from typing import Annotated

sys.stdout.reconfigure(encoding="utf-8")

from pydantic import BaseModel

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.server.mcpserver.resolve import Elicit, Resolve


class CityConfirm(BaseModel):
    """elicitation 表单 schema（spec 规定只允许原始类型字段）。"""

    city: str


def ask_city(context: Context) -> Elicit[CityConfirm]:
    """resolver：向客户端征求 city 值（form elicitation）。"""
    return Elicit(message="请确认实验室所在城市", schema=CityConfirm)


server = MCPServer(name="cap-probe")


@server.tool()
def book_room(
    city: Annotated[str, Resolve(ask_city)],
    guest: str,
) -> dict:
    """预订会议室（演示）：city 由 resolver 向客户端征求。"""
    return {"booked_city": city, "guest": guest}


async def on_elicit(context, params):
    """组 A 的 elicitation 回调：自动回答 city=广州。"""
    print("ELICIT-CB> 收到征求:", params.message[:40])
    from mcp.types import ElicitResult

    return ElicitResult(action="accept", content={"city": "广州"})


async def group_b_no_capability() -> None:
    """组 B：不传 elicitation_callback → 客户端 envelope 无 elicitation。"""
    print("--- 组 B：客户端未声明 elicitation capability ---")
    async with Client(server) as client:
        try:
            result = await client.call_tool("book_room", {"guest": "张三"})
            print("B> is_error:", result.is_error)
            if result.is_error:
                for piece in result.content:
                    print("B> content:", str(piece)[:300])
        except BaseException as exc:
            def walk(ex, depth=0):
                print(" " * depth, type(ex).__module__ + "." + type(ex).__name__, str(ex)[:300])
                if hasattr(ex, "exceptions"):
                    for sub in ex.exceptions:
                        walk(sub, depth + 2)
            walk(exc)


async def group_a_with_capability() -> None:
    """组 A：传 elicitation_callback → envelope 声明 elicitation。"""
    print("--- 组 A：客户端声明 elicitation capability（回调自动应答）---")
    async with Client(server, elicitation_callback=on_elicit) as client:
        result = await client.call_tool("book_room", {"guest": "张三"})
        print("A> is_error:", result.is_error)
        print("A> structured:", result.structured_content)


async def main() -> None:
    await group_b_no_capability()
    await group_a_with_capability()


if __name__ == "__main__":
    asyncio.run(main())
