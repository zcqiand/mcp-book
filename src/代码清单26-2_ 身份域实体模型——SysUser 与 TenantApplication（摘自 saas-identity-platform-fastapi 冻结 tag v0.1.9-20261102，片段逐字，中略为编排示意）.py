class SysUser(Base):
    __tablename__ = 'sys_user'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='sys_user_pkey'),
        Index('uk_sys_user_email', 'email', unique=True),
        Index('uk_sys_user_mobile', 'mobile', unique=True),
        Index('uk_sys_user_username', 'username', unique=True)
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('uuid_generate_v4()'))
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('1'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('0'))
    email: Mapped[Optional[str]] = mapped_column(String(128))
    mobile: Mapped[Optional[str]] = mapped_column(String(32))
    locked_until: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    oauth_access_token: Mapped[list['OauthAccessToken']] = relationship('OauthAccessToken', back_populates='user')
    oauth_code: Mapped[list['OauthCode']] = relationship('OauthCode', back_populates='user')
    tenant_member: Mapped[list['TenantMember']] = relationship('TenantMember', back_populates='user')
    oauth_refresh_token: Mapped[list['OauthRefreshToken']] = relationship('OauthRefreshToken', back_populates='user')
# ……（中略：OauthClient、Tenant、OauthAccessToken 等其余身份域实体类，计数口径沿第 24 章注记，不在本清单展开）……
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