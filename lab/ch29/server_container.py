"""容器形态的实验室检测记录查询 server（第 29 章实装件）。

由第 9 章 lab/ch09/server_http.py 改造而来：三原语与工具注册逐字一致
（LABS / TEST_RECORDS / MAX_LIMIT 与两个工具的业务面零变化），改造只动两处：
1. 监听地址 127.0.0.1 换成 0.0.0.0——容器内的 127.0.0.1 是容器自己的回环，
   绑在那里端口映射也把流量送不进来，容器化部署必须绑全部网卡；
2. 日志级别改读环境变量（MCP_LOG_LEVEL，compose env_file 注入）——
   配置进部署清单，这是「配置复现」的落点；端口不进 env，保持进程内
   声明（8290），其一致性由 EXPOSE 与 compose ports 同值核对承担。

容器路线申报（2026-12-18 实测环境）：本机无容器运行时（bash 与 PowerShell
双侧均无 docker 命令），镜像构建与容器起服未实测；本文件 + Dockerfile +
docker-compose.yml 三件以「干净 venv 等价构式」实测（deploy_check.py
STAGE-1/2）：等价 venv 只装 Dockerfile 声明的依赖集，
安装解析同源，容器内安装内容一致性由此传递。正文涉及镜像/容器的表述均以
申报口径为准，零容器量化数字。

运行方式（在 mcp-book 仓根）：
    python lab/ch29/server_container.py
    （等价验证环境：chapters/_work/verify-ch029/.venv 的 python）
依赖版本（version-lock.json 冻结口径）：mcp==2.3.0（v2 线，spec revision 2026-07-28）。

受控环境声明：
    1. 演示数据为内存结构（列表），进程退出即失，非真实经营数据；
    2. 无真实库无真实凭据——本 server 无数据库依赖，演示数据内置；
    3. 仅教学演示，非生产部署教程；生产部署面摘录见冻结仓 Dockerfile 与 deploy/。
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API）
import logging
import os

from mcp.server import MCPServer

# 日志级别从环境变量读：部署清单里改配置不改代码，这是容器化配置面的最小样例。
# 取值缺省 INFO——.env.example 不给也照样起，清单声明与进程缺省双落点。
_LOG_LEVEL = os.environ.get("MCP_LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, _LOG_LEVEL, logging.INFO))
log = logging.getLogger("lab-query")

# 以下两段演示数据与第 9 章 server_http.py 逐字一致：
# 容器化只动传输配置面，不动工具面——读者对照两份文件时，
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

# 单次查询的返回条数上限（与第 9 章同值同义）。
MAX_LIMIT = 50

# 两个工具共用同一个 server 实例（与第 9 章同名单 lab-query）。
server = MCPServer(name="lab-query")


@server.tool()
def list_labs() -> list[dict[str, str]]:
    """返回全部实验室的清单（演示数据）。"""
    return LABS


@server.tool()
def get_test_records(lab_name: str, limit: int = 10) -> list[dict[str, str]]:
    """按实验室名查询检测记录（演示数据），最多返回 limit 条。

    lab_name 必须是 list_labs 返回清单中的实验室名；
    limit 取值范围为 1-50，超出范围视为调用方参数错误。
    """
    valid_names = {lab["lab_name"] for lab in LABS}
    if lab_name not in valid_names:
        raise ValueError(
            f"未知实验室名: {lab_name}，请改用 list_labs 返回的名称之一: {sorted(valid_names)}"
        )
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit 超出合法区间 1-{MAX_LIMIT}: {limit}")
    matched = [record for record in TEST_RECORDS if record["lab_name"] == lab_name]
    return matched[:limit]


if __name__ == "__main__":
    # 容器形态的监听面：host 取 0.0.0.0（容器外可达的前提），
    # 端口 8290 沿随书仓 82xx 惯例顺延，避开在册端口与双仓保留端口 5207/5107。
    # 与冻结仓 X07 契约（端口钉死 CMD）不同，随书仓教学面把端口开放给部署清单——
    # 两种口径的差异与取舍在正文展开；本文件缺省值与 Dockerfile CMD、
    # compose ports、.env.example 四处同值，改一处须四处同步。
    log.info("lab-query 容器形态启动：host=0.0.0.0 port=8290 log_level=%s", _LOG_LEVEL)
    server.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=8290,
        streamable_http_path="/mcp",
    )
