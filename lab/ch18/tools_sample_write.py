"""第一批真实库写入工具：检测记录登记与判定流转 tools（第 18 章示例）。

工具面只开检测记录域两个写端点对应的工具（E 编号沿用第 15 章表 15-1）：
- register_test_record ← E116 POST /api/test-records（登记检测记录）
- set_record_verdict   ← E120 PATCH /api/test-records/{id}/verdict（判定流转）
读面（E115/E117）归第 17 章查询工具，本章不复读。

写入工具三件套：
- 事务边界：每个工具函数内 `with SessionLocal() as session, session.begin():`
  显式开事务——with 块正常退出即 commit，块内任何异常（含业务 ToolError）
  退出即 rollback，不落半截数据；flush 放在事务内，让外键违约在提交前显形。
- 幂等设计（登记）：幂等键 = 客户端提供的 record_id，直接落主键。冻结 tag
  v0.1.6-20261210 的 TestRecords 实体除主键外没有任何业务唯一约束
  （sample_id/tenant_id 上只有普通索引 idx_test_records_sample /
  idx_test_records_tenant，parameter_code 无索引），「约束兜底」只能落
  在主键上——所以选型是
  客户端自带幂等键而非业务键推导。重复登记提前查重（事务内 get），
  命中即返回既有记录 + IDEMPOTENT_REPLAY 态（温柔拒绝，不报错崩面）；
  极端并发下查重与插入之间的竞态由主键唯一约束兜底（IntegrityError →
  CONSTRAINT_REJECTED，不产生双行）。
- 幂等设计（判定）：判定天然幂等方向——记录未判定时设置成功
  （VERDICT_SET）；已判定同值重复设置幂等通过（VERDICT_ALREADY_SET，
  零写入）；已判定异值重复设置温柔拒绝（VERDICT_CONFLICT，不覆盖改判）。
  实码 test_records_set_verdict 允许任意覆盖（verdict 直接赋值），工具层
  收紧为「判定一经成立不覆盖」，边界差异在正文明示（第 16 章边界表同款）。

「复用仓内还是另起」的答案落在 import 链上（与第 17 章同款）：
- 实体：import 冻结 tag 实码 lab_management_system_fastapi.entities 的
  Samples/TestRecords，禁另起 ORM、禁重定义实体列；
- 会话：复用家族三件套（normalize_database_url 方言归一 + pool_pre_ping +
  sessionmaker(expire_on_commit=False)），与组合根 app.py 逐行同构；
- 时间戳：镜像家族 impl/inspection_support.now_iso 的输出口径
  （UTC ISO_OFFSET 形，+00:00 后缀非 Z）——但不直接 import 它：
  该函数所在模块的 import 链经 impl/context.py 拖进 fastapi，而 MCP 工具
  进程的 venv 不装 Web 框架（第 17 章读工具只 import entities+config，
  没踩这条链）。镜像只保证「格式逐字一致」，两侧行的 created_at/updated_at
  在数据库里可比、可排序。

运行前置（在 mcp-book 仓根）：
    1. 案例仓 lab-management-system-fastapi（tag v0.1.6-20261210）快照 src
       已加入 PYTHONPATH（工具 import 的就是这套实码）；
    2. env DATABASE_URL 指向可连的 PostgreSQL（fail-fast，禁默认值兜底）。
运行方式：
    .venv/Scripts/python.exe lab/ch18/tools_sample_write.py
stdio 传输下本文件自身不产生输出——server 的「输出」就是协议报文，
用 lab/ch18/_work/write_run.py（回执）与 lab/ch18/idempotency_exp/（实验）拉起验证。

依赖版本（version-lock.json 冻结口径）：
    mcp==2.3.0（spec revision 2026-07-28）/ SQLAlchemy 2.1.1 / python 3.11
实测回执：output/xr-know-027/_work/receipts/ch18-write-run.txt
"""

# 协议基准：MCP spec revision 2026-07-28
# SDK 版本：mcp==2.3.0（v2 线现行 API；v1 中本类曾名 FastMCP）
import json
import os
from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from lab_management_system_fastapi.entities import Samples, TestRecords
from lab_management_system_fastapi.impl.config import normalize_database_url
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# env fail-fast（家族硬规则，impl/config.py 同款口径）：连不上库的工具
# 宁可启动即红，也不带默认连接串静默挂到错误环境上
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("env DATABASE_URL required（禁默认值兜底）")


def build_session_factory(database_url: str) -> sessionmaker:
    """家族会话三件套（app.py create_app 逐行同构）：方言归一 + 预检 + 不过期。

    为什么照抄而不是重写：写入工具与读工具共享同一个连接面，方言与池行为
    分叉会让「同一份数据两种视图」；expire_on_commit=False 让提交后返回的
    记录体不依赖过期刷新，工具拿到的是已提交的值。
    """
    engine = create_engine(normalize_database_url(database_url), pool_pre_ping=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


SessionLocal = build_session_factory(DATABASE_URL)

# 家族 dev 默认租户（LAB_SAAS_DEFAULT_TENANT_ID 同源）。第 18 章工具层仍无
# 鉴权上下文（token 面在第 14 章），与第 17 章读工具同口径：显式参数占位，
# 真实部署应从凭证取租户
DEFAULT_TENANT = "TENANT-001"

# 判定值域（工具层收紧）：取实码 ReceiptResult 枚举的非空值（pass/fail）。
# 实码 verdict 列是自由文本（PATCH 请求体 StrictStr 无枚举），但家族码表
# 只认这两个判定值——工具在入口拦下脏值，不让"判定 Excellence"这类
# 模型幻觉词落库污染报表统计面
VALID_VERDICTS = ("pass", "fail")

def _now_iso() -> str:
    """家族 inspection_support.now_iso 的镜像（UTC ISO_OFFSET 形，+00:00 后缀）。

    不直接 import 的原因见文件头「复用仓内还是另起」：import 链拖 fastapi。
    镜像实现逐字对齐家族源（datetime.now(UTC).isoformat()），不另造格式。
    """
    return datetime.now(UTC).isoformat()


server = MCPServer(name="lab-test-record-write")


def error_payload(error_code: str, message: str, retryable: bool, hint: str, **extra: object) -> str:
    """结构化错误负载 → JSON 文本（第 12 章实测形态：负载只能进 message 文本）。

    2.3.0 实测 isError=true 的结果不带 structuredContent，content 文本是
    模型唯一能读到的失败说明——按码分支（不按文本匹配）的前提是
    同一类业务错误全仓一个 error_code，字段名保持业务侧 snake_case。
    """
    body = {"error_code": error_code, "message": message, "retryable": retryable, "hint": hint, **extra}
    return json.dumps(body, ensure_ascii=False)


def _db_guard(exc: SQLAlchemyError, op: str) -> ToolError:
    """数据库三态之一：连接/查询失败 → DB_UNAVAILABLE（可重试）。

    写域沿用第 17 章同款三态基座：环境故障是可重试态，与业务拒绝
    （retryable=false）分流，模型才知道该重试还是该改参数。
    """
    return ToolError(error_payload(
        "DB_UNAVAILABLE",
        f"数据库{op}失败: {type(exc).__name__}: {exc}",
        retryable=True,
        hint="检查 DATABASE_URL 与数据库可达性后重试",
    ))


def _record_row(row: TestRecords) -> dict[str, object]:
    """实体行 → 业务字典（列名原样 snake_case，双轨口径：结构性字段归协议）。"""
    return {
        "id": row.id,
        "sample_id": row.sample_id,
        "parameter_code": row.parameter_code,
        "standard_code": row.standard_code,
        "requirement_code": row.requirement_code,
        "requirement": row.requirement,
        "result": row.result,
        "verdict": row.verdict,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _reject(error_code: str, message: str, hint: str, **extra: object) -> ToolError:
    """业务拒绝态统一出口：retryable 一律 false——参数不改，重试必然再拒。"""
    return ToolError(error_payload(error_code, message, retryable=False, hint=hint, **extra))


def _register_in_tx(session, args: dict) -> dict:
    """事务内登记路径：前置校验 → 幂等查重 → insert → flush。

    本函数内任何 raise（含业务 ToolError）都会让 session.begin() 的 with 块
    异常退出即回滚——事务边界不依赖调用方记得 rollback，这是用
    with session.begin() 而不是手写 begin/commit/rollback 的原因。
    """
    sample = session.get(Samples, args["sample_id"])
    if sample is None or sample.tenant_id != args["tenant_id"]:
        # 前置校验（samples_impl create 镜像：receipt miss → 404）：他人租户行
        # 同样按 miss 处理，不向外确认「存在但不属于你」（隔离语义）
        raise _reject(
            "SAMPLE_NOT_FOUND", f"样品不存在: {args['sample_id']}",
            hint="先用 list_samples（第 17 章查询工具）定位有效样品主键",
        )
    existing = session.get(TestRecords, args["record_id"])
    if existing is not None:
        same_business = (
            existing.tenant_id == args["tenant_id"]
            and existing.sample_id == args["sample_id"]
            and existing.parameter_code == args["parameter_code"]
        )
        if same_business:
            # 幂等命中：同一幂等键 + 同一业务键 = 同一笔登记的重放。
            # 温柔拒绝——返回既有记录标识，调用方据此继续后续流程而不是
            # 当失败处理；零写入（连 updated_at 都不动，重放不留痕迹）
            return {
                "state": "IDEMPOTENT_REPLAY",
                "record": _record_row(existing),
                "note": "重复登记已折叠：返回既有记录，未产生新行",
            }
        # 幂等键撞车：同键不同载荷（他人租户的键，或同租户下键被复用）。
        # 这是真冲突不是重放——绝不能把别人的数据当「你登记过的」返回
        raise _reject(
            "RECORD_ID_TAKEN", f"record_id 已被占用: {args['record_id']}",
            hint="换一个新的 record_id 重试；该键对应的既有登记与本请求载荷不一致",
            taken_by_tenant=existing.tenant_id,
        )
    now = _now_iso()
    row = TestRecords(
        id=args["record_id"],
        tenant_id=args["tenant_id"],
        sample_id=args["sample_id"],
        parameter_code=args["parameter_code"],
        standard_code=args["standard_code"],
        requirement_code=args["requirement_code"],
        requirement=args["requirement"],
        result=args["result"],
        verdict=args["verdict"],
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    # 事务内显式 flush：让 parameter_code/standard_code 的外键违约在提交前
    # 显形（镜像实码「无业务前置校验，FK 撞库」语义——字典对不上由约束拦，
    # 工具层不再自建一套参数字典缓存）。违约 → IntegrityError → with 块回滚
    session.flush()
    return {"state": "CREATED", "record": _record_row(row)}


def _verdict_in_tx(session, record_id: str, verdict: str, tenant_id: str) -> dict:
    """事务内判定路径：存在性前置校验 → 幂等分流 → update。

    状态前置校验落在「记录存在 + 判定未成立」两道：查无记录给定位线索，
    已判定异值给冲突拒绝——镜像 _scoped_row 的租户 miss 语义（他人租户行
    按 miss 处理，不确认存在性）。
    """
    row = session.get(TestRecords, record_id)
    if row is None or row.tenant_id != tenant_id:
        raise _reject(
            "VERDICT_RECORD_NOT_FOUND", f"检测记录不存在: {record_id}",
            hint="先用第 17 章查询工具确认记录主键（登记工具返回的 record.id）",
        )
    previous = row.verdict
    if previous is not None and previous != verdict:
        # 异值重复判定：温柔拒绝而非覆盖改判（工具层收紧，实码允许覆盖——
        # 边界差异在正文明示）。拒绝发生在任何写入之前，事务零副作用
        raise _reject(
            "VERDICT_CONFLICT",
            f"记录 {record_id} 已判定为 {previous}，与请求判定 {verdict} 冲突",
            hint="判定一经成立不允许覆盖改判；如需变更请走人工改判流程后重录",
            current_verdict=previous,
        )
    if previous == verdict:
        # 同值重复判定：幂等通过——零写入（updated_at 保持原值），调用方
        # 拿到与首次判定一致的记录体，重试不产生任何副作用
        return {
            "state": "VERDICT_ALREADY_SET",
            "record": _record_row(row),
            "note": "判定值与既有判定一致，幂等通过，未更新任何字段",
        }
    row.verdict = verdict
    row.updated_at = _now_iso()
    # 变更经 ORM 单元工作区，with 块正常退出即 commit——单行 UPDATE
    # 本身原子，事务边界在这里的意义是把「校验 + 写入」锁进同一把锁内
    return {"state": "VERDICT_SET", "record": _record_row(row)}


@server.tool()
def register_test_record(
    record_id: str,
    sample_id: str,
    parameter_code: str,
    requirement: str,
    result: str,
    standard_code: str | None = None,
    requirement_code: str | None = None,
    verdict: str | None = None,
    tenant_id: str = DEFAULT_TENANT,
) -> dict[str, object]:
    """登记一条检测记录（真实库，test_records 表；E116 POST /api/test-records 语义）。

    幂等键为 record_id（客户端生成，如 "TR-2026-1217-0001"）：首次登记返回
    state=CREATED；同一 record_id 重复提交返回既有记录 + state=IDEMPOTENT_REPLAY
    （不报错、不产生新行）。重试安全：网络超时后原样重发即可。

    Args:
        record_id: 检测记录主键，客户端生成的幂等键，全局唯一
        sample_id: 样品主键（samples.id，必须已存在且属于当前租户）
        parameter_code: 检测参数代码（须在检测字典 inspection_parameters 内，
            字典外值由外键约束拒绝并整体回滚）
        requirement: 检测要求文本（如 "28d 抗压强度 ≥ 30.0 MPa"）
        result: 检测结果文本（如 "34.2 MPa"）
        standard_code: 判定标准代码（可选，须在 inspection_standards 内）
        requirement_code: 要求编号（可选）
        verdict: 判定值（可选，pass/fail；留空表示待判定）
        tenant_id: 租户（默认家族 dev 租户；真实部署应取自鉴权上下文）
    """
    # 必填校验（契约必填层镜像：实码 400 前置）：四业务必填 + 幂等键非空。
    # 在事务外拦下，不占用连接——参数错误连开事务的资格都没有
    missing = [
        name for name, value in (
            ("record_id", record_id), ("sample_id", sample_id),
            ("parameter_code", parameter_code), ("requirement", requirement),
            ("result", result),
        ) if not str(value).strip()
    ]
    if missing:
        raise _reject(
            "INVALID_ARGUMENT", f"必填字段为空: {', '.join(missing)}",
            hint="四个业务必填（sample_id/parameter_code/requirement/result）与幂等键 record_id 均不能为空",
            missing=missing,
        )
    if verdict is not None and verdict not in VALID_VERDICTS:
        raise _reject(
            "INVALID_ARGUMENT", f"verdict 取值非法: {verdict!r}",
            hint=f"判定值只认 {'/'.join(VALID_VERDICTS)}（家族码表 ReceiptResult）；留空表示待判定",
        )
    args = {
        "record_id": record_id, "sample_id": sample_id,
        "parameter_code": parameter_code, "standard_code": standard_code,
        "requirement_code": requirement_code, "requirement": requirement,
        "result": result, "verdict": verdict, "tenant_id": tenant_id,
    }
    try:
        with SessionLocal() as session, session.begin():
            outcome = _register_in_tx(session, args)
    except IntegrityError as exc:
        # 约束违约（外键/主键）：with 块已异常退出即回滚，库内零残留。
        # 与「可重试的环境故障」分流：约束不修，重试必再拒
        raise _reject(
            "CONSTRAINT_REJECTED", f"写入被数据库约束拒绝: {type(exc).__name__}",
            hint="检查 parameter_code/standard_code 是否在检测字典内；"
                 "record_id 撞车时换新键重试",
        ) from exc
    except OperationalError as exc:
        raise _db_guard(exc, "连接") from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "写入") from exc
    return outcome


@server.tool()
def set_record_verdict(
    record_id: str,
    verdict: str,
    tenant_id: str = DEFAULT_TENANT,
) -> dict[str, object]:
    """设置检测记录判定（真实库；E120 PATCH /api/test-records/{id}/verdict 语义）。

    幂等方向：记录未判定时设置成功（state=VERDICT_SET）；已判定同值重复设置
    幂等通过（state=VERDICT_ALREADY_SET，零写入）；已判定异值拒绝
    （VERDICT_CONFLICT，不覆盖改判）。

    Args:
        record_id: 检测记录主键（登记工具返回的 record.id）
        verdict: 判定值，pass（合格）或 fail（不合格）
        tenant_id: 租户（默认家族 dev 租户；真实部署应取自鉴权上下文）
    """
    if verdict not in VALID_VERDICTS:
        # 值域前置校验（工具层收紧）：脏判定值在入口拦下，不进事务
        raise _reject(
            "INVALID_ARGUMENT", f"verdict 取值非法: {verdict!r}",
            hint=f"判定值只认 {'/'.join(VALID_VERDICTS)}（家族码表 ReceiptResult）",
        )
    try:
        with SessionLocal() as session, session.begin():
            outcome = _verdict_in_tx(session, record_id, verdict, tenant_id)
    except OperationalError as exc:
        raise _db_guard(exc, "连接") from exc
    except SQLAlchemyError as exc:
        raise _db_guard(exc, "写入") from exc
    return outcome


if __name__ == "__main__":
    # stdio 传输：server 挂在标准输入输出上，由客户端进程拉起；
    # run() 阻塞运行，直到客户端断开连接（ch6 同款入口形态）
    server.run(transport="stdio")
