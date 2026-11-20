"""Request size limit, applied before the framework reads the body.

The upload endpoint counts bytes while it writes, but by then the multipart parser
has already spooled the whole body. A request that announces a body larger than the
limit is refused here, before any of it is read. A request with no Content-Length
(chunked) still meets the streamed check of the endpoint.
"""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MSG_BODY_TOO_LARGE = "Berkas terlalu besar. Batasnya 25 MB."
MSG_BAD_CONTENT_LENGTH = "Permintaan tidak bisa dibaca: Content-Length harus berupa angka."


def announced_length(value: bytes) -> int | None:
    """The body size a Content-Length header announces, or None when it is not a size."""
    text = value.decode("latin-1").strip()
    # `int()` would also take "+5", "1_000", and other digits than 0 to 9.
    if not text or not all(char in "0123456789" for char in text):
        return None
    return int(text)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            for name, value in scope["headers"]:
                if name != b"content-length":
                    continue
                length = announced_length(value)
                if length is None:
                    # Not an upload that is too large: the request itself is malformed.
                    response = JSONResponse({"detail": MSG_BAD_CONTENT_LENGTH}, status_code=400)
                    await response(scope, receive, send)
                    return
                if length > self.max_bytes:
                    response = JSONResponse({"detail": MSG_BODY_TOO_LARGE}, status_code=413)
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)
