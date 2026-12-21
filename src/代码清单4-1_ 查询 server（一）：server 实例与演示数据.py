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