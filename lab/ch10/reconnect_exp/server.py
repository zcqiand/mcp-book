"""断线重连实验 server——由 lab/ch09/server_http.py 派生（第 10 章实验件）。

演示数据与工具名、参数、函数逻辑与第 9 章一致（改造只动参数面；文件头与工具 docstring 为本章改写），差异仅在：
- 监听端口 8211（ch9 用 8210）；
- 会话管理器参数改为命令行可调——断线重连实验需要把空闲超时压到
  秒级才能在回执里实测「过期会话 404」，生产默认值 1800 秒要等半小时；
- get_test_records 的错误提示文案（报错不再附带合法名称清单）。

运行方式（在 mcp-book 仓根，通常由 reconnect_check.py 自动拉起，
手工实验时也可单独启动）：
    .venv/Scripts/python.exe lab/ch10/reconnect_exp/server.py
    .venv/Scripts/python.exe lab/ch10/reconnect_exp/server.py --max-sessions 2 --port 8213

依赖版本（version-lock.json 冻结口径，实测环境 2026-12-17）：
    mcp==2.3.0（v2 线，spec revision 2026-07-28）

协议层口径：spec 2026-07-28 revision 起协议层已无握手与 session 概念；
本文件调的 session_idle_timeout / max_sessions 是 SDK 传输层会话管理器
参数面（清单 9-2 实锚字面），只作用于握手期口径的兼容流量（无版本头或握手期头值）；带 2026-07-28 版本头的 modern 请求不建传输层会话
（回执 ch10-reconnect-run.txt RAW-MODERN 段读数在案）。
"""

import argparse

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
from mcp.server import MCPServer

# 以下两段演示数据与第 4/9 章逐字一致：实验只动传输层参数面，
# 读者对照 ch9 清单时业务数据零变化。
LABS = [
    {"lab_id": "LAB-001", "lab_name": "检测一室", "city": "北京"},  # 演示数据
    {"lab_id": "LAB-002", "lab_name": "检测二室", "city": "上海"},  # 演示数据
    {"lab_id": "LAB-003", "lab_name": "环境实验室", "city": "广州"},  # 演示数据
]

# 检测记录演示数据（共 10 条，覆盖三个实验室），
# conclusion 枚举口径（合格/不合格）与第 4/9 章一致。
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

MAX_LIMIT = 50

server = MCPServer(name="lab-query")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    return LABS


@server.tool()
def get_test_records(lab_name: str, limit: int = 10) -> list[dict[str, str]]:
    """按实验室名查询检测记录（演示数据），最多返回 limit 条。"""
    valid_names = {lab["lab_name"] for lab in LABS}
    if lab_name not in valid_names:
        raise ValueError(f"未知实验室名: {lab_name}")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit 超出合法区间 1-{MAX_LIMIT}: {limit}")
    matched = [record for record in TEST_RECORDS if record["lab_name"] == lab_name]
    return matched[:limit]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="第 10 章断线重连实验 server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8211)
    # 实验默认 6 秒：空闲超时必须压到秒级，重连实验才能在回执里
    # 实测「超时会话 404」；生产默认 1800 秒（清单 9-2 实锚值）
    parser.add_argument("--session-idle-timeout", type=float, default=6.0)
    # 上限默认沿用 SDK 默认 10000；并发上限实验（_work_ 探针件）用
    # --max-sessions 2 压到 2 来实测 503 拒绝
    parser.add_argument("--max-sessions", type=int, default=10000)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    # 传输参数面逐字对应 run_streamable_http_async 的 keyword-only
    # 形参（清单 9-2 实锚）；本例只覆盖与实验相关的三个
    server.run(
        transport="streamable-http",
        host=args.host,
        port=args.port,
        streamable_http_path="/mcp",
        session_idle_timeout=args.session_idle_timeout,
        max_sessions=args.max_sessions,
    )
