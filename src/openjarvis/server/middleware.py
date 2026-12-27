"""Security middleware -- HTTP security headers and request guards."""

from __future__ import annotations

from typing import Any

MAX_INGEST_REQUEST_BYTES = 50 * 1024 * 1024
MAX_UPLOAD_FILE_BYTES = 25 * 1024 * 1024

__all__ = [
    "MAX_INGEST_REQUEST_BYTES",
    "MAX_UPLOAD_FILE_BYTES",
    "RequestBodyLimitMiddleware",
    "SECURITY_HEADERS",
    "create_security_middleware",
]


class RequestBodyLimitMiddleware:
    """Limit request bodies on document-ingestion routes."""

    _LIMITED_PATHS = frozenset(
        {
            "/v1/connectors/upload/ingest",
            "/v1/connectors/upload/ingest/files",
        }
    )

    def __init__(self, app, max_bytes: int = MAX_INGEST_REQUEST_BYTES) -> None:  # noqa: ANN001
        self.app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] not in self._LIMITED_PATHS
        ):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        try:
            content_length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            content_length = 0
        if content_length > self._max_bytes:
            await self._too_large(scope, receive, send)
            return

        received_bytes = 0
        response_started = False

        async def limited_receive():  # noqa: ANN001
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self._max_bytes:
                    raise _RequestBodyTooLarge
            return message

        async def track_response(message):  # noqa: ANN001
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, track_response)
        except _RequestBodyTooLarge:
            if response_started:
                raise
            await self._too_large(scope, receive, send)

    async def _too_large(self, scope, receive, send) -> None:  # noqa: ANN001
        from starlette.responses import JSONResponse

        response = JSONResponse(
            {"detail": f"Request body exceeds {self._max_bytes} bytes"},
            status_code=413,
        )
        await response(scope, receive, send)


class _RequestBodyTooLarge(Exception):
    pass


def create_security_middleware() -> Any:
    """Create a FastAPI middleware that adds security headers.

    Returns a middleware class/callable, or None if FastAPI is not available.

    Headers added:
    - X-Content-Type-Options: nosniff
    - X-Frame-Options: DENY
    - X-XSS-Protection: 1; mode=block
    - Strict-Transport-Security: max-age=31536000; includeSubDomains
    - Referrer-Policy: strict-origin-when-cross-origin
    - Permissions-Policy: camera=(), microphone=(), geolocation=()

    OPTIONS requests are passed through without headers so that
    CORS preflight is not blocked.
    """
    try:
        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.requests import Request
        from starlette.responses import Response
    except ImportError:
        return None

    class SecurityHeadersMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next: Any) -> Response:
            # Let CORS preflight requests pass through without
            # security headers that would conflict with CORS.
            if request.method == "OPTIONS":
                return await call_next(request)

            response = await call_next(request)
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            # microphone=(self): the chat UI records voice input from this same
            # origin. An empty allowlist blocked its own feature.
            response.headers["Permissions-Policy"] = (
                "camera=(), microphone=(self), geolocation=()"
            )
            # media-src blob: lets the UI play synthesized speech; font-src/img-src
            # data: allows bundled inline woff2 fonts and SVG textures.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                "font-src 'self' data:; img-src 'self' data: blob:; "
                "media-src 'self' blob:"
            )
            return response

    return SecurityHeadersMiddleware


# Also export the header values as constants for testing
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(self), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "font-src 'self' data:; img-src 'self' data: blob:; media-src 'self' blob:"
    ),
}
