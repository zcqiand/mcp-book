def _resolve_role(session: Session, role_id: str) -> SysRole:
    """纯 findById（不校验 tenant 归属，:129-132 镜像）；不存在 → 404。"""
    row = session.get(SysRole, uuid_or_bad_request(role_id))
    if row is None:
        raise NotFoundError(f"role not found: {role_id}")
    return row