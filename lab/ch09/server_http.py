"""实验室检测记录查询 server——Streamable HTTP 传输版（第 9 章示例）。

由第 4 章的 lab/ch04/server.py（stdio 版）改造而来：
三原语与工具注册保持逐字一致（list_labs 名录与检测记录演示数据同 ch4 口径），
只改传输层——run() 的传输参数从 "stdio" 换成 "streamable-http"，
并显式指定监听地址与端口。

运行方式（在 mcp-book 仓根）：
    .venv/Scripts/python.exe lab/ch09/server_http.py
启动后 server 监听 http://127.0.0.1:8210/mcp，
用 lab/ch09/connect_check.py 或 MCP Inspector 可远程连通验证。

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）
    sse-starlette==3.5.1（mcp 传递依赖，pip show 实测，满足 >=3.0.0 约束）
    uvicorn==0.54.0 / starlette==1.7.0（均为 mcp 传递依赖）

run() 现行口径实锚（本机 venv inspect 实测，2026-12-17）：
- MCPServer.run(transport, **kwargs) 为同步方法，内部 anyio.run 拉起 uvicorn；
- 传输枚举值共三个：Literal["stdio", "sse", "streamable-http"]，默认 "stdio"；
- "streamable-http" 分派到 run_streamable_http_async，keyword-only 参数：
    host="127.0.0.1", port=8000, streamable_http_path="/mcp",
    json_response=False, stateless_http=False, event_store=None,
    retry_interval=None, max_request_body_size=4194304,
    session_idle_timeout=1800, max_sessions=10000, transport_security=None。
  v2 已把传输配置移入 run()（v1 的 settings 构造参数形态废止）。
- SSE 在 2.3.0 中的落点：mcp/server/streamable_http.py 从 sse_starlette
  导入 EventSourceResponse（实测该模块第 39 行导入、第 59 行定义
  CONTENT_TYPE_SSE = "text/event-stream"）——SSE 不是独立传输层，
  而是 Streamable HTTP 的流式响应通道（json_response=False 时
  POST 响应可升级为 text/event-stream 事件流回传，是否切换由
  延迟提交决定：handler 发出通知或 15 秒窗口耗尽才提交）。
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
from mcp.server import MCPServer

# 以下两段演示数据与第 4 章 server.py 逐字一致：
# 改造只动传输层，不动工具面——读者对照两份文件时，
# 差异应且仅应在文件头与 __main__ 块里，业务数据零变化。
LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]

# 检测记录演示数据（共 10 条，覆盖三个实验室）。
# conclusion 字段只允许「合格」/「不合格」两个取值，
# 与正文约定的枚举口径一致，避免示例代码引入多余的分支判断。
TEST_RECORDS = [
    {"record_id": "REC-001", "lab_name": "检测一室", "sample_code": "S-2024-0101", "item": "混凝土抗压强度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-002", "lab_name": "检测一室", "sample_code": "S-2024-0102", "item": "混凝土抗压强度", "conclusion": "不合格"},  # 演示数据
    {"record_id": "REC-003", "lab_name": "检测一室", "sample_code": "S-2024-0103", "item": "钢筋屈服强度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-004", "lab_name": "检测一室", "sample_code": "S-2024-0104", "item": "水泥安定性", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-005", "lab_name": "检测二室", "sample_code": "S-2024-0201", "item": "钢筋拉伸强度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-006", "lab_name": "检测二室", "sample_code": "S-2024-0202", "item": "防水卷材不透水性", "conclusion": "不合格"},  # 演示数据
    {"record_id": "REC-007", "lab_name": "检测二室", "sample_code": "S-2024-0203", "item": "砂浆稠度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-008", "lab_name": "环境实验室", "sample_code": "S-2024-0301", "item": "室内空气甲醛浓度", "conclusion": "合格"},  # 演示数据
    {"record_id": "REC-009", "lab_name": "环境实验室", "sample_code": "S-2024-0302", "item": "室内空气苯浓度", "conclusion": "不合格"},  # 演示数据
    {"record_id": "REC-010", "lab_name": "环境实验室", "sample_code": "S-2024-0303", "item": "土壤pH值", "conclusion": "合格"},  # 演示数据
]

# 单次查询的返回条数上限：既防止一次调用把全部记录倾倒给客户端，
# 也让 limit 参数的校验区间（1-50）有明确的业务含义。
MAX_LIMIT = 50

# 两个工具共用同一个 server 实例；name 进入 server 元数据，
# 客户端同时连接多个 server 时靠它区分来源。
server = MCPServer(name="lab-query")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    # 装饰器写法注意：2.3.0 必须 @server.tool() 带括号调用，裸写
    # @server.tool 会在注册阶段抛 TypeError（v1 FastMCP 允许裸用，迁移易踩）。
    # 函数名与 docstring 直接成为工具名与描述；返回类型标注
    # list[dict[str, str]] 由 SDK 解析进工具元数据，客户端可据此渲染。
    return LABS


@server.tool()
def get_test_records(lab_name: str, limit: int = 10) -> list[dict[str, str]]:
    """按实验室名查询检测记录（演示数据），最多返回 limit 条。

    lab_name 必须是 list_labs 返回清单中的实验室名；
    limit 取值范围为 1-50，超出范围视为调用方参数错误。
    """
    # 参数校验先于查询：非法入参直接报错，而不是返回空列表伪装成功——
    # 「查错了名字」和「确实没有记录」对调用方是两种不同的信号。
    # 用集合而非列表做成员判断：O(1) 查找，且不依赖 LABS 的排列顺序。
    valid_names = {lab["lab_name"] for lab in LABS}
    if lab_name not in valid_names:
        # 错误消息里用 sorted() 给出确定顺序的合法值，便于客户端对照重试
        raise ValueError(
            f"未知实验室名: {lab_name}，请改用 list_labs 返回的名称之一: {sorted(valid_names)}"
        )
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit 超出合法区间 1-{MAX_LIMIT}: {limit}")
    # 先过滤后截断：limit 作用于匹配结果而非全表，语义与 SQL 的 LIMIT 一致
    matched = [record for record in TEST_RECORDS if record["lab_name"] == lab_name]
    return matched[:limit]


if __name__ == "__main__":
    # 守卫的作用：本文件被 import（如测试复用数据常量）时不启动服务，
    # 只有作为脚本执行才进入服务循环。
    # Streamable HTTP 传输：server 不再挂在标准输入输出上由客户端进程拉起，
    # 而是独立监听 HTTP 端口，客户端从任意进程经 URL 连入。
    # host/port/path 三项均取自 run_streamable_http_async 的 keyword-only
    # 参数（实锚见文件头）；端口 8210 避开随书双仓保留端口 5207/5107。
    server.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8210,
        streamable_http_path="/mcp",
    )
