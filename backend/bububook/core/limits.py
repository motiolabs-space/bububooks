"""Request size limit, applied before the framework reads the body.

The upload endpoint counts bytes while it writes, but by then the multipart parser
has already spooled the whole body. A request that announces a body larger than the
limit is refused here, before any of it is read. A request with no Content-Length
(chunked) still meets the streamed check of the endpoint.
"""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MSG_BODY_TOO_LARGE = "Berkas terlalu besar. Batasnya 25 MB."


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            for name, value in scope["headers"]:
                if name != b"content-length":
                    continue
                try:
                    too_large = int(value) > self.max_bytes
                except ValueError:
                    too_large = True
                if too_large:
                    response = JSONResponse({"detail": MSG_BODY_TOO_LARGE}, status_code=413)
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)
