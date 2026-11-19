"""Host and Origin checks: the app only answers under a name it knows.

BubuBook has no login, so "it listens on 127.0.0.1" is the whole protection of a local
install. That is not enough against DNS rebinding: a web page the user visits can point
its own domain name at 127.0.0.1 and then read the API (and `GET /api/backup`, the whole
database) from the browser as if it were its own site. The browser still sends that
page's name in the `Host` header, so a request is served only when `Host` is one of the
names of this install: `localhost`, `127.0.0.1`, `[::1]`, the address the app was told
to listen on, and the names in `BUBU_ALLOWED_HOSTS`.

A request that changes something and carries an `Origin` header from another site is
refused too (a form or script on another page posting to the app).
"""

from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")
ALLOW_ALL = "*"
# Addresses that mean "every interface": nobody types them in a browser.
_UNSPECIFIED = {"0.0.0.0", "::", "[::]", ""}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

MSG_HOST_REFUSED = (
    "Alamat ini tidak dikenali BubuBook. Buka lewat localhost, atau tambahkan nama "
    "alamatnya ke BUBU_ALLOWED_HOSTS."
)
MSG_ORIGIN_REFUSED = "Permintaan dari situs lain ditolak."


def host_name(value: str) -> str:
    """`Example.com:8787` -> `example.com`, `[::1]:8787` -> `[::1]`. Empty when unusable."""
    name = value.strip().lower()
    if name.startswith("["):
        end = name.find("]")
        return name[: end + 1] if end != -1 else ""
    if name.count(":") > 1:
        # An IPv6 address written without brackets (only in a setting, never in a header).
        return f"[{name}]"
    return name.split(":", 1)[0].rstrip(".")


def allowed_hosts(extra: str = "", bind_host: str = "") -> frozenset[str]:
    """The names this install answers under. Holds `*` when every name is allowed."""
    names = set(LOCAL_HOSTS)
    for item in [*extra.split(","), bind_host]:
        item = item.strip()
        if item == ALLOW_ALL:
            names.add(ALLOW_ALL)
        elif item not in _UNSPECIFIED:
            name = host_name(item)
            if name:
                names.add(name)
    return frozenset(names)


def _header(scope: Scope, wanted: bytes) -> str | None:
    for name, value in scope["headers"]:
        if name == wanted:
            return str(value.decode("latin-1"))
    return None


def _origin_host(origin: str) -> str:
    """The host of an Origin header. Empty for `null` or anything that is not a URL."""
    try:
        return host_name(urlsplit(origin.strip()).netloc.rsplit("@", 1)[-1])
    except ValueError:
        return ""


class HostCheckMiddleware:
    def __init__(self, app: ASGIApp, allowed: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(allowed)
        self.allow_all = ALLOW_ALL in self.allowed

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self.allow_all:
            await self.app(scope, receive, send)
            return
        if host_name(_header(scope, b"host") or "") not in self.allowed:
            await JSONResponse({"detail": MSG_HOST_REFUSED}, status_code=400)(scope, receive, send)
            return
        origin = _header(scope, b"origin")
        if (
            origin is not None
            and scope.get("method", "GET") not in SAFE_METHODS
            and _origin_host(origin) not in self.allowed
        ):
            await JSONResponse({"detail": MSG_ORIGIN_REFUSED}, status_code=403)(
                scope, receive, send
            )
            return
        await self.app(scope, receive, send)
