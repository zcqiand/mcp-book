"""TestRecordsApiImpl —— 检测记录 6 端点（M03.F03.I01，REQ-2026-006 批5），
语义对照 lab-springboot TestRecordService + TestRecordMapper + TestRecordRepository
+ TestRecordController。

- tenant 收口：findByTenantIdAndId 镜像，他人租户行 miss → 404。
- list：仅 sampleId 过滤 + ORDER BY updated_at DESC, id；envelope 缺省 page=1 /
  pageSize=20（家族约定）；parameterCode 契约入参 springboot controller 接受后
  不传 service（不过滤）——镜像同款忽略（REQ-2026-006 澄清第 4 条）。
- create：id = TR-<uuid4>；契约必填校验层 400 前置；无业务前置校验（sample/
  parameter FK 撞库 500 双侧一致不特判）。
- update：applyUpdate 镜像——六字段（parameterCode/standardCode/requirementCode/
  requirement/result/verdict）None 跳过 + updatedAt=now；sample_id 不在列
  （业务键建后恒定，有意遗漏镜像）。
- verdict：只改 verdict + updatedAt（springboot controller `body == null ? null :
  body.getVerdict()` 镜像——body 整体缺省时 verdict 置 null）。
- delete：命中 → 204（组合根按 /api/test-records/ DELETE 前缀收口）。
"""

# （中略：import 链、_record_dto/_scoped_row 辅助函数与各端点方法体未录）

# applyUpdate 镜像：sample_id 有意不在列（业务键建后恒定）
_UPDATE_FIELDS = (
    "parameter_code",
    "standard_code",
    "requirement_code",
    "requirement",
    "result",
    "verdict",
)

# （中略：class 头与 list/create/get/update 各端点方法体未录；set_verdict 缩进为原文件原样）

    async def test_records_set_verdict(
        self, id: str, test_records_set_verdict_request: TestRecordsSetVerdictRequest
    ) -> TestRecord:
        ctx = get_context()
        claims = require_login(ctx)
        row = _scoped_row(ctx, current_tenant_or_default(ctx, claims), id)
        body = test_records_set_verdict_request
        row.verdict = None if body is None else body.verdict
        row.updated_at = now_iso()
        ctx.session.commit()
        ctx.session.refresh(row)
        return _record_dto(row)