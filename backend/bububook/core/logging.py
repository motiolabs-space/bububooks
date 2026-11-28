"""Logging setup.

Never log raw statement contents or transaction descriptions, here or anywhere else.

The access log of Uvicorn prints the request line, and a request line carries what the
user typed: `GET /api/transactions?search=...`. `protect_access_log` puts a filter on
that logger which cuts every query string, so the log keeps the method, the path, and
the status and nothing else. The app factory calls it, so it holds however the server
is started (`bububook start`, `uvicorn bububook.main:create_app --factory`, reload).

A browser that drops a connection in the middle of an answer (an abandoned video
request, a closed tab) makes asyncio on Windows log an ERROR with a traceback, although
nothing is wrong. `quiet_dropped_connections` turns exactly that record into one INFO
line and leaves every other asyncio error as it is.
"""

import logging

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
ACCESS_LOGGER = "uvicorn.access"
ASYNCIO_LOGGER = "asyncio"
# What asyncio's exception handler writes when closing a transport fails; both the
# proactor (Windows) and the selector event loop name the callback this way.
DROPPED_CONNECTION_CALLBACK = "._call_connection_lost("


def strip_query(target: str) -> str:
    """A request target without its query string."""
    return target.split("?", 1)[0]


class QueryStringFilter(logging.Filter):
    """Cut the query string from every access log record. Never drops a record."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and args:
            # Uvicorn passes (client, method, path with query, HTTP version, status).
            # Every text argument is cut, so a change in that order cannot leak one.
            record.args = tuple(
                strip_query(value) if isinstance(value, str) else value for value in args
            )
        elif isinstance(record.msg, str) and not args:
            record.msg = strip_query(record.msg)
        return True


def protect_access_log() -> None:
    """Keep query strings out of the Uvicorn access log. Safe to call more than once."""
    logger = logging.getLogger(ACCESS_LOGGER)
    if not any(isinstance(item, QueryStringFilter) for item in logger.filters):
        logger.addFilter(QueryStringFilter())


class DroppedConnectionFilter(logging.Filter):
    """Make the "client went away" record of the Windows event loop one quiet line.

    The record this is about, and nothing else: the asyncio logger, an exception that
    is a `ConnectionResetError` or a `ConnectionAbortedError` (the other side closed the
    socket), raised inside the transport's own `_call_connection_lost` callback. An
    error with another type, or the same type from another place (the app's own code,
    a database driver), keeps its level and its traceback. Never drops a record.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        if not isinstance(error, ConnectionResetError | ConnectionAbortedError):
            return True
        if DROPPED_CONNECTION_CALLBACK not in record.getMessage():
            return True
        record.levelno = logging.INFO
        record.levelname = logging.getLevelName(logging.INFO)
        record.msg = "a client closed its connection before the answer was complete (%s)"
        record.args = (type(error).__name__,)
        record.exc_info = None
        record.exc_text = None
        return True


def quiet_dropped_connections() -> None:
    """Install `DroppedConnectionFilter` on the asyncio logger. Safe to call more than once."""
    logger = logging.getLogger(ASYNCIO_LOGGER)
    if not any(isinstance(item, DroppedConnectionFilter) for item in logger.filters):
        logger.addFilter(DroppedConnectionFilter())


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(level=level, format=LOG_FORMAT)
    protect_access_log()
    quiet_dropped_connections()
