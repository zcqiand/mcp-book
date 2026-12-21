# 协议基准 spec 2026-07-28；SDK mcp==2.3.0
"""ch13 SDK 实装面探针 server：注册齐 resource 静态/模板/blob 三形态与 prompt 多形态。

用途：给 inspect_resources_prompts.py（编排形态）拉起，纯探针件，不进正文清单。
输入：无（编排形态经 --serve 拉起，streamable-http 常驻）。
Output：stdout 仅 SDK 日志，实验读数全部由编排形态打印。
是否确定性：是（固定数据、固定端口、无随机数）。
复用提示：仅本章探针用；正式 lab 件是 report_resource.py / prompt_templates.py。
"""

import argparse
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.types import EmbeddedResource, TextResourceContents

HOST = "127.0.0.1"
PORT = 8216  # 避开 ch9-ch12 已占用端口与双仓保留端口

server = MCPServer(name="ch13-probe")

# 演示数据：手工周报样例，正式版在 report_resource.py 中逐字一致
WEEKLY_REPORTS = {
    "2026-W50": "本周收到样品 42 件，完成检测 35 件，合格率 96.9%，积压 7 件。",
    "2026-W51": "本周收到样品 38 件，完成检测 41 件，合格率 98.1%，积压 4 件。",
}


@server.resource("stats://weekly/latest", name="latest-weekly", mime_type="text/plain")
def latest_weekly() -> str:
    return WEEKLY_REPORTS["2026-W51"]


@server.resource("stats://weekly-index", mime_type="application/json")
def weekly_index() -> bytes:
    # 返回 bytes：SDK 会把 bytes 内容装进 blob 字段——探针验证二进制读数形态
    import json

    return json.dumps({"weeks": list(WEEKLY_REPORTS.keys())}, ensure_ascii=False).encode("utf-8")


@server.resource("stats://weekly/{week_id}", mime_type="text/plain")
def weekly_by_id(week_id: str) -> str:
    return WEEKLY_REPORTS.get(week_id, f"周报 {week_id} 不存在")


@server.tool()
async def publish_update(ctx: Context) -> str:
    """探针专用：触发一次 resource 更新通知（notify_resource_updated）。"""
    await ctx.notify_resource_updated("stats://weekly/latest")
    return "notified"


@server.prompt()
def weekly_brief(week_id: str, focus: str = "概况") -> str:
    """生成周报摘要的消息模板。"""
    return f"请基于周报 {week_id} 写一段{focus}摘要。"


@server.prompt()
def weekly_review(week_id: str) -> list:
    """多消息模板：user 提问 + assistant 先答框架，验证 messages 序列形态。"""
    return [
        {"role": "user", "content": f"请审阅周报 {week_id}，指出数据异常。"},
        {"role": "assistant", "content": "我先按样品量、合格率、积压三项逐条核对。"},
    ]


@server.prompt()
def weekly_embedded(week_id: str) -> list:
    """内嵌 resource 的模板：content type=resource，验证模板引用资源的形态。"""
    return [
        {
            "role": "user",
            "content": EmbeddedResource(
                type="resource",
                resource=TextResourceContents(
                    uri=f"stats://weekly/{week_id}",
                    mime_type="text/plain",
                    text=WEEKLY_REPORTS.get(week_id, ""),
                ),
            ),
        }
    ]


def run_serve(port: int) -> None:
    server.run(transport="streamable-http", host=HOST, port=port, streamable_http_path="/mcp")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if args.serve:
        run_serve(args.port)
