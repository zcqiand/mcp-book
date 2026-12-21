class TenantApplication(Base):
    __tablename__ = 'tenant_application'
    __table_args__ = (
        ForeignKeyConstraint(['client_id'], ['oauth_client.client_id'], ondelete='CASCADE', name='tenant_application_client_id_oauth_client_client_id_fk'),
        ForeignKeyConstraint(['tenant_id'], ['tenant.id'], ondelete='CASCADE', name='tenant_application_tenant_id_tenant_id_fk'),
        PrimaryKeyConstraint('id', name='tenant_application_pkey'),
        Index('idx_tenant_application_client_id', 'client_id'),
        Index('uk_tenant_client', 'tenant_id', 'client_id', unique=True)
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('uuid_generate_v4()'))
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('1'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    expire_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    client: Mapped['OauthClient'] = relationship('OauthClient', back_populates='tenant_application')
    tenant: Mapped['Tenant'] = relationship('Tenant', back_populates='tenant_application')