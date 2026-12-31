from __future__ import annotations

from flask import Flask, Request, Response, request

from .errors import Refused

LOCAL_NAMES = ("127.0.0.1", "localhost", "[::1]")
READING = frozenset({"GET", "HEAD", "OPTIONS"})
CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "media-src 'self' blob:",
        "connect-src 'self'",
        "manifest-src 'self'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    )
)
HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
}


def protect(app: Flask) -> None:
    @app.before_request
    def refuse_strangers() -> None:
        host = check_host(request)
        check_origin(request, host)

    @app.after_request
    def add_headers(response: Response) -> Response:
        for name, value in HEADERS.items():
            response.headers[name] = value
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def check_host(incoming: Request) -> str:
    host = incoming.environ.get("HTTP_HOST", "").lower()
    port = incoming.environ["SERVER_PORT"]
    allowed = {f"{name}:{port}" for name in LOCAL_NAMES}
    if port == "80":
        allowed |= set(LOCAL_NAMES)
    if host not in allowed:
        raise Refused("This address does not belong to VoiceNotes.", "forbidden_host")
    return host


def check_origin(incoming: Request, host: str) -> None:
    origin = incoming.headers.get("Origin")
    site = incoming.headers.get("Sec-Fetch-Site")
    if incoming.method in READING:
        if incoming.path.startswith("/api/") and site in ("cross-site", "same-site"):
            raise Refused("Other websites cannot read VoiceNotes.", "forbidden_origin")
        return
    same_origin = origin is None or origin.lower() == f"http://{host}"
    same_site = site is None or site == "same-origin"
    if (origin is None and site is None) or not same_origin or not same_site:
        raise Refused("Other websites cannot change anything in VoiceNotes.", "forbidden_origin")
