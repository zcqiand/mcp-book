    async def samples_list_samples(
        self,
        page: int | None,
        page_size: int | None,
        receipt_id: str | None,
        keyword: str | None,
    ) -> SamplesListSamples200Response:
        ctx = get_context()
        claims = require_login(ctx)
        tenant = current_tenant_or_default(ctx, claims)
        rows = (
            ctx.session.query(Samples)
            .filter(Samples.tenant_id == tenant)
            .order_by(Samples.created_at.desc(), Samples.sample_code)
            .all()
        )
        if receipt_id:
            rows = [r for r in rows if r.receipt_id == receipt_id]
        if keyword:
            kw = keyword.lower()
            rows = [
                r
                for r in rows
                if kw in (r.sample_code or "").lower() or kw in (r.sample_name or "").lower()
            ]
        return SamplesListSamples200Response(
            items=[_sample_dto(r) for r in rows],
            page=page if page is not None else 1,
            pageSize=page_size if page_size is not None else 20,
            total=len(rows),
        )