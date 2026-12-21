"""第 4 章客户端验证脚本：拉起 lab/ch04/server.py 并依次调用两个工具。

不属于书稿代码清单，仅用于实测验证 server 行为与错误回传形态。
运行方式（在 mcp-book 仓根）：.venv/Scripts/python.exe lab/ch04/call_demo.py
"""

import sys
from pathlib import Path

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import asyncio

from mcp import Client, StdioServerParameters

# 相对 call_demo.py 自身定位 server.py，脚本在哪个工作目录下运行都能找到目标
SERVER_PATH = str(Path(__file__).resolve().parent / "server.py")


def text_of(result) -> str:
    """把 CallToolResult 的内容块提取成纯文本，正常结果与错误结果共用同一路径。"""
    return "\n".join(getattr(item, "text", str(item)) for item in result.content)


async def main() -> None:
    # command 用当前解释器，保证子进程与客户端跑在同一个 venv 里
    params = StdioServerParameters(command=sys.executable, args=[SERVER_PATH])
    async with Client(params) as client:
        # Client 的方法都是协程，必须逐个 await，不能像同步方法那样连写
        tools = await client.list_tools()
        print("TOOLS>", ", ".join(tool.name for tool in tools.tools))

        labs = await client.call_tool("list_labs")
        print("RECORDS>", text_of(labs))

        records = await client.call_tool(
            "get_test_records", {"lab_name": "检测一室", "limit": 3}
        )
        print("RECORDS>", text_of(records))

        failed = await client.call_tool("get_test_records", {"lab_name": "不存在的实验室"})
        # 如实区分两种结局：错误经 is_error 标志回传，还是异常直接抛出
        if failed.is_error:
            print("ERROR>", text_of(failed))
        else:
            print("ERROR> 调用未按预期报错，is_error =", failed.is_error)


if __name__ == "__main__":
    asyncio.run(main())
