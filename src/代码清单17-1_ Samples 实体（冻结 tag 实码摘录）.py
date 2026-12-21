class Samples(Base):
    __tablename__ = "samples"
    __table_args__ = (
        ForeignKeyConstraint(
            ["receipt_id"], ["sample_receipts.id"], ondelete="CASCADE", name="samples_receipt_fk"
        ),
        PrimaryKeyConstraint("id", name="samples_pkey"),
        Index("idx_samples_receipt", "receipt_id"),
        Index("idx_samples_tenant", "tenant_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    receipt_id: Mapped[str] = mapped_column(Text, nullable=False)
    sample_code: Mapped[str] = mapped_column(Text, nullable=False)
    ext: Mapped[object] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''::text"))
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''::text"))
    tenant_id: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''::text"))
    sample_name: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    specification: Mapped[str | None] = mapped_column(Text)
    grade: Mapped[str | None] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(Text)
    manufacturer: Mapped[str | None] = mapped_column(Text)
    structural_part: Mapped[str | None] = mapped_column(Text)
    represent_quantity: Mapped[str | None] = mapped_column(Text)
    sample_quantity: Mapped[str | None] = mapped_column(Text)
    batch_number: Mapped[str | None] = mapped_column(Text)
    supply_unit: Mapped[str | None] = mapped_column(Text)
    arrival_date: Mapped[str | None] = mapped_column(Text)
    sampling_date: Mapped[str | None] = mapped_column(Text)
    curing_condition: Mapped[str | None] = mapped_column(Text)
    age: Mapped[str | None] = mapped_column(Text)
    remark: Mapped[str | None] = mapped_column(Text)

    receipt: Mapped["SampleReceipts"] = relationship("SampleReceipts", back_populates="samples")
    test_records: Mapped[list["TestRecords"]] = relationship("TestRecords", back_populates="sample")