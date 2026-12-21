# 协议基准 spec 2026-07-28；SDK mcp==2.3.0（MCPServer 现行 API）
"""最小 prompts server：暴露一个提示模板，验证 prompt 原语的注册与取用链路。"""

from mcp.server.mcpserver import MCPServer

server = MCPServer(name="prompts-demo")


# prompt 是「客户端控制的模板」：参数由使用方填入，产出一条消息草稿而非执行计算，
# 返回单个字符串会被 SDK 包装成一条 user 消息——这正是它与 tool/resource 的分界
@server.prompt()
def inspection_report(lab_name: str) -> str:
    """生成一份实验室巡检报告的消息模板。"""
    return f"请为 {lab_name} 起草一份巡检报告：列出发现的问题、风险等级与整改期限。"


if __name__ == "__main__":
    server.run(transport="stdio")
