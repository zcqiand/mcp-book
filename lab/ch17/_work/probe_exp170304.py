# -*- coding: utf-8 -*-
# 用途：EXP17-04 注释施改后的行为不变探针——单发 tools/call（list_samples page=1 page_size=2）
#       验证注释改动未影响 server 注册与查询行为；确定性（同输入同输出）
# 输入：无参数；复用 query_run.py 的库连接与冻结仓 src 常量口径
# Output：stdout 单发摘要；不写回执（防覆写 ch17-query-run.txt 破坏 f-c6 逐字对拍）
# 复用提示：一次性探针；重跑前先跑 seed_db.py 重建种子
import asyncio
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

from mcp import Client, StdioServerParameters

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "tools_sample_query.py")

DB_URL = "postgresql://postgres:postgres@127.0.0.1:54321/lab_ch17_verify"
FROZEN_SRC = r"D:\qiand-life\1-projects\xr-knowledge-suite\output\xr-know-027\chapters\_work\verify-ch015\lab-tag\src"


async def main():
    env = {**os.environ, "DATABASE_URL": DB_URL, "PYTHONPATH": FROZEN_SRC}
    params = StdioServerParameters(
        command=sys.executable,
        args=[os.path.abspath(SERVER)],
        env=env,
        cwd=os.path.abspath(os.path.join(HERE, "..", "..", "..")),
    )
    async with Client(params) as client:
        tools = await client.list_tools()
        names = sorted(t.name for t in tools)
        print("tools/list:", names)
        result = await client.call_tool("list_samples", {"page": 1, "page_size": 2})
        if result.is_error:
            print("PROBE FAIL: error result", result.content[0].text[:120])
            sys.exit(1)
        sc = result.structured_content
        print("PROBE OK: items=%s total=%s" % (len(sc["items"]), sc["total"]))
        # 锚点对拍：与回执 CALL-1 同种子数据口径（id 主键升序首两条）
        ids = [it["sample_id"] for it in sc["items"]]
        print("first_ids:", ids)


asyncio.run(main())
