class Samples(Base):
    __tablename__ = "samples"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    receipt_id: Mapped[str] = mapped_column(Text, nullable=False)
    sample_code: Mapped[str] = mapped_column(Text, nullable=False)
    ext: Mapped[object] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    sample_name: Mapped[str | None] = mapped_column(Text)
    sample_quantity: Mapped[str | None] = mapped_column(Text)


class TestRecords(Base):
    __tablename__ = "test_records"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    sample_id: Mapped[str] = mapped_column(Text, nullable=False)
    parameter_code: Mapped[str] = mapped_column(Text, nullable=False)
    requirement: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str] = mapped_column(Text, nullable=False)
    verdict: Mapped[str | None] = mapped_column(Text)


class Contracts(Base):
    __tablename__ = "contracts"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    contract_code: Mapped[str] = mapped_column(Text, nullable=False)
    client_unit: Mapped[str] = mapped_column(Text, nullable=False)
    project_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'::text"))
    tenant_id: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''::text"))


class SampleReceipts(Base):
    __tablename__ = "sample_receipts"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    contract_id: Mapped[str] = mapped_column(Text, nullable=False)
    commission_code: Mapped[str] = mapped_column(Text, nullable=False)
    category_code: Mapped[str] = mapped_column(Text, nullable=False)
    flow_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'receiving'::text")
    )
    issued_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True))