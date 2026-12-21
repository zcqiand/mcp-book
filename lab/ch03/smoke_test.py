"""第 3 章 smoke test：以 SDK 客户端依次连接三个最小 server，验证三原语链路。

章级验证脚本，不进正文清单。输出确定性：固定入参、无时间戳、无随机数。
"""

import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

# Windows 控制台默认 GBK：显式转 UTF-8 保证中文读数逐字节可复现
sys.stdout.reconfigure(encoding="utf-8")

# 依据本文件自身位置定位 server 脚本：在仓根执行 python lab/ch03/smoke_test.py 即可复现
BASE_DIR = Path(__file__).resolve().parent


def server_params(filename: str) -> StdioServerParameters:
    # command 取当前解释器：保证拉起的 server 与本脚本同 venv、同一份 mcp 安装
    return StdioServerParameters(command=sys.executable, args=[str(BASE_DIR / filename)])


async def check_tools() -> None:
    async with Client(server_params("server_tools.py")) as client:
        tools = await client.list_tools()
        print("TOOLS>", "list:", [t.name for t in tools.tools])
        result = await client.call_tool("get_sample_count", {"lab_name": "实验室一"})
        payload = result.structured_content if result.structured_content is not None else result.content[0].text
        print("TOOLS>", "call:", payload)


async def check_resources() -> None:
    async with Client(server_params("server_resources.py")) as client:
        resources = await client.list_resources()
        print("RESOURCES>", "list:", [str(r.uri) for r in resources.resources])
        contents = await client.read_resource("stats://weekly")
        print("RESOURCES>", "read:", contents.contents[0].text)


async def check_prompts() -> None:
    async with Client(server_params("server_prompts.py")) as client:
        prompts = await client.list_prompts()
        print("PROMPTS>", "list:", [p.name for p in prompts.prompts])
        prompt = await client.get_prompt("inspection_report", {"lab_name": "实验室一"})
        msg = prompt.messages[0]
        print("PROMPTS>", "get:", f"{msg.role}: {msg.content.text}")


async def main() -> None:
    await check_tools()
    await check_resources()
    await check_prompts()


if __name__ == "__main__":
    asyncio.run(main())
