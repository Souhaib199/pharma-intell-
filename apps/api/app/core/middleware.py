from contextvars import ContextVar
from uuid import UUID, uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

REQUEST_ID_HEADER = "X-Request-ID"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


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
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        reset_handle = _request_id.set(request_id)

        try:
            response = await call_next(request)
        finally:
            _request_id.reset(reset_handle)

        response.headers[REQUEST_ID_HEADER] = request_id
        return response
