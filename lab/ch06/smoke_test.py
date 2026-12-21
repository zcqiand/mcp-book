"""第 6 章冒烟验证脚本：分别拉起正件与故障件 server，对照 list_tools 结果。

不属于书稿代码清单，仅用于实测验证装饰器注册行为：
- 正件 lab/ch06/server_stdio.py：list_tools 应返回 2 条（list_labs / echo_payload）；
- 故障件 lab/ch06/server_stdio_fault.py：list_tools 应只返回 1 条（list_labs），
  echo_payload 因缺 @server.tool() 装饰器而缺席。

运行方式（在 mcp-book 仓根）：.venv/Scripts/python.exe lab/ch06/smoke_test.py
"""

import sys
from pathlib import Path

# Windows 控制台默认 GBK 编码，显式切到 UTF-8 才能打印中文结果不乱码
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import asyncio

from mcp import Client, StdioServerParameters

# 相对本脚本定位两份 server，脚本在哪个工作目录下运行都能找到目标
HERE = Path(__file__).resolve().parent
SERVER_OK = str(HERE / "server_stdio.py")
SERVER_FAULT = str(HERE / "server_stdio_fault.py")


async def list_tool_names(server_path: str) -> list[str]:
    """拉起指定 server，返回 list_tools 得到的工具名清单（按协议返回顺序）。"""
    # command 用当前解释器，保证子进程与客户端跑在同一个 venv 里
    params = StdioServerParameters(command=sys.executable, args=[server_path])
    async with Client(params) as client:
        tools = await client.list_tools()
        return [tool.name for tool in tools.tools]


async def main() -> None:
    ok_names = await list_tool_names(SERVER_OK)
    print("=== 正件 server_stdio.py ===")
    for name in ok_names:
        print("TOOL>", name)
    print("COUNT>", len(ok_names))

    fault_names = await list_tool_names(SERVER_FAULT)
    print("=== 故障件 server_stdio_fault.py ===")
    for name in fault_names:
        print("TOOL>", name)
    print("COUNT>", len(fault_names))

    # 退出码反映验证结论而非仅仅「跑没跑完」：断言失败时 exit 1，
    # 便于把本脚本挂进后续章节的回归检查。
    if ok_names != ["list_labs", "echo_payload"]:
        print("FAIL> 正件工具清单与预期不符:", ok_names)
        raise SystemExit(1)
    if fault_names != ["list_labs"]:
        print("FAIL> 故障件工具清单与预期不符:", fault_names)
        raise SystemExit(1)
    print("PASS> 正件 2 条工具，故障件缺 echo_payload 仅剩 1 条，符合预期")


if __name__ == "__main__":
    asyncio.run(main())
