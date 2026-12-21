"""家族错误契约：ErrorResponse {code,message}，异常 → HTTP 映射镜像 lab-springboot
GlobalExceptionHandler（REQ-2026-002 T-2）：

- IllegalArgumentException → 400 BAD_REQUEST（本仓 BadRequestError）
- SecurityException / AuthenticationException → 401 INVALID_CREDENTIALS
- NoSuchElementException → 404 NOT_FOUND
- SaasAuthException 按子类分流：InvalidGrant → 400 INVALID_GRANT /
  UnauthorizedClient → 401 INVALID_CREDENTIALS / 其余 → 502 SAAS_UPSTREAM_ERROR
- MenusUnavailableException → 503 MENUS_UNAVAILABLE
"""

from __future__ import annotations


class ApiError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BadRequestError(ApiError):
    status_code = 400
    code = "BAD_REQUEST"


class InvalidCredentialsError(ApiError):
    status_code = 401
    code = "INVALID_CREDENTIALS"


class ForbiddenError(ApiError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(ApiError):
    status_code = 404
    code = "NOT_FOUND"