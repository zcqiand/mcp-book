"""查询类 MCP server：实验室检测记录查询（第 4 章示例）。

用 MCPServer 暴露两个只读工具：
- list_labs：返回实验室清单；
- get_test_records：按实验室名过滤检测记录，可用 limit 限制条数。

客户端先经 list_tools 发现这两个工具，再逐个 call_tool 调用；
工具名与描述直接来自下面的函数签名与 docstring，无须另行登记。

本文件的所有数据都是模块内写死的演示数据，不连接任何真实数据库，
复制后可直接运行；换真实数据源时只需替换两个常量的来源。
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
# 注意导入路径：v2 把类名改为 MCPServer 并放在 mcp.server 命名空间下，
# v1 的 mcp.server.fastmcp 旧路径在 v2 只保留迁移指引，不再可用。
from mcp.server import MCPServer

# 为什么用模块级常量而非函数内局部变量：工具函数应保持无状态，
# 数据与逻辑分离后清单内容一目了然，后续接真实数据源也只改这一处。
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
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起（第 6 章展开）；
    # run() 阻塞运行，直到客户端断开连接。
    server.run(transport="stdio")
