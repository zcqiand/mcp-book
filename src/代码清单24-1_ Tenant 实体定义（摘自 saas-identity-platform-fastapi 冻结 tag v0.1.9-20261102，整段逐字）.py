class Tenant(Base):
    __tablename__ = 'tenant'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='tenant_pkey'),
        Index('uk_tenant_key', 'tenant_key', unique=True)
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('uuid_generate_v4()'))
    tenant_key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('1'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))

    oauth_access_token: Mapped[list['OauthAccessToken']] = relationship('OauthAccessToken', back_populates='tenant')
    oauth_code: Mapped[list['OauthCode']] = relationship('OauthCode', back_populates='tenant')
    sys_role: Mapped[list['SysRole']] = relationship('SysRole', back_populates='tenant')
    tenant_application: Mapped[list['TenantApplication']] = relationship('TenantApplication', back_populates='tenant')
    tenant_member: Mapped[list['TenantMember']] = relationship('TenantMember', back_populates='tenant')
    oauth_refresh_token: Mapped[list['OauthRefreshToken']] = relationship('OauthRefreshToken', back_populates='tenant')