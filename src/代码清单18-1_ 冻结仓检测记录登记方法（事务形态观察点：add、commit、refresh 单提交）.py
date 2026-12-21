    async def test_records_create_test_record(
        self, create_test_record_request: CreateTestRecordRequest
    ) -> TestRecord:
        ctx = get_context()
        claims = require_login(ctx)
        tenant = current_tenant_or_default(ctx, claims)
        body = create_test_record_request
        now = now_iso()
        row = TestRecords(
            id=f"TR-{uuid4()}",
            tenant_id=tenant,
            sample_id=body.sample_id,
            parameter_code=body.parameter_code,
            standard_code=body.standard_code,
            requirement_code=body.requirement_code,
            requirement=body.requirement,
            result=body.result,
            verdict=body.verdict,
            created_at=now,
            updated_at=now,
        )
        ctx.session.add(row)
        ctx.session.commit()
        ctx.session.refresh(row)
        return _record_dto(row)