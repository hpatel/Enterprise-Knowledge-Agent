"""Security middleware: hardening HTTP headers + optional CORS.

- Adds security headers (CSP, X-Content-Type-Options, X-Frame-Options,
  Referrer-Policy, HSTS) to every response.
- Optionally wires CORSMiddleware when CORS origins are configured
  (empty = same-origin only, which is the default for the Next.js proxy).
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import Settings

# Content-Security-Policy: default-src 'self'; the backend serves JSON/SSE,
# so restrict everything to same-origin. Adjust if the frontend needs to load
# resources directly from the backend origin.
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'"
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Set hardening response headers on every response."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response


def configure_security(app: FastAPI, settings: Settings) -> None:
    """Add security headers + CORS (if configured) to the app."""
    # Order matters on some ASGI servers: add CORS first, then headers, so the
    # header middleware still wraps the CORS response.
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=settings.cors_method_list,
            allow_headers=settings.cors_header_list,
        )
    app.add_middleware(SecurityHeadersMiddleware)
