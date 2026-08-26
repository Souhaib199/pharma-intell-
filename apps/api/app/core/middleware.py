from contextvars import ContextVar
import logging
from time import monotonic
from uuid import UUID, uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

REQUEST_ID_HEADER = "X-Request-ID"
DEFAULT_PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
)

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("app.http")


def get_request_id() -> str | None:
    return _request_id.get()


def _is_valid_request_id(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False

    return True


def resolve_request_id(incoming_request_id: str | None) -> str:
    if incoming_request_id and _is_valid_request_id(incoming_request_id):
        return incoming_request_id

    return str(uuid4())


class RequestIDMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, app_name: str) -> None:
        super().__init__(app)
        self.app_name = app_name

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        reset_handle = _request_id.set(request_id)
        started_at = monotonic()
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            duration_ms = round((monotonic() - started_at) * 1000, 2)
            path = request.scope.get("path", request.url.path)
            logger.info(
                "http_request",
                extra={
                    "app_name": self.app_name,
                    "duration_ms": duration_ms,
                    "method": request.method,
                    "path": path,
                    "request_id": request_id,
                    "service": self.app_name,
                    "status_code": status_code,
                },
            )
            _request_id.reset(reset_handle)

        response.headers[REQUEST_ID_HEADER] = request_id
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: ASGIApp,
        *,
        enabled: bool,
        hsts_enabled: bool,
        hsts_max_age: int,
        content_security_policy: str | None,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.hsts_enabled = hsts_enabled
        self.hsts_max_age = hsts_max_age
        self.content_security_policy = content_security_policy

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)

        if not self.enabled:
            return response

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = DEFAULT_PERMISSIONS_POLICY

        if self.content_security_policy:
            response.headers["Content-Security-Policy"] = self.content_security_policy

        if self.hsts_enabled:
            response.headers["Strict-Transport-Security"] = (
                f"max-age={self.hsts_max_age}; includeSubDomains"
            )

        return response
