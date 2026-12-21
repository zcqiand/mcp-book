class TenantMember(Base):
    __tablename__ = 'tenant_member'
    __table_args__ = (
        ForeignKeyConstraint(['tenant_id'], ['tenant.id'], ondelete='CASCADE', name='tenant_member_tenant_id_tenant_id_fk'),
        ForeignKeyConstraint(['user_id'], ['sys_user.id'], ondelete='CASCADE', name='tenant_member_user_id_sys_user_id_fk'),
        PrimaryKeyConstraint('id', name='tenant_member_pkey'),
        Index('idx_tenant_member_tenant_id', 'tenant_id'),
        Index('idx_tenant_member_user_id', 'user_id'),
        Index('uk_tenant_user', 'tenant_id', 'user_id', unique=True)
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('uuid_generate_v4()'))
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    is_owner: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text('1'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    member_name: Mapped[Optional[str]] = mapped_column(String(64))

    tenant: Mapped['Tenant'] = relationship('Tenant', back_populates='tenant_member')
    user: Mapped['SysUser'] = relationship('SysUser', back_populates='tenant_member')
    role: Mapped[list['SysRole']] = relationship('SysRole', secondary='tenant_member_role', back_populates='member')