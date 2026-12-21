# 三类查询工具的安全投影白名单（字段暴露面）：
#   users       ← sys_user（剔除 password 域敏感字段）
#   applications← tenant_application + oauth_client（剔除 client_secret）
#   tokens      ← oauth_access_token（剔除 access_token 本体）
USER_SAFE_FIELDS = ("id", "username", "email", "mobile", "status", "failed_attempts")
APP_SAFE_FIELDS = ("client_id", "client_name", "status", "expire_time")
TOKEN_SAFE_FIELDS = ("token_id", "client_id", "token_type", "expires_at", "revoked")
SENSITIVE_FIELDS = ("password_hash", "client_secret", "access_token")

# ……（中略：演示身份域数据 DEMO_IDENTITY，字段面镜像清单 26-2 冻结口径）……

def project(row: dict[str, Any], safe_fields: tuple[str, ...]) -> dict[str, Any]:
    """安全投影：只保留白名单字段（字段暴露面收在工具层一处）。"""
    return {key: row[key] for key in safe_fields if key in row}