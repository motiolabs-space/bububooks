"""Logging setup.

Never log raw statement contents or transaction descriptions, here or anywhere else.

The access log of Uvicorn prints the request line, and a request line carries what the
user typed: `GET /api/transactions?search=...`. `protect_access_log` puts a filter on
that logger which cuts every query string, so the log keeps the method, the path, and
the status and nothing else. The app factory calls it, so it holds however the server
is started (`bububook start`, `uvicorn bububook.main:create_app --factory`, reload).
"""

import logging

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
ACCESS_LOGGER = "uvicorn.access"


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


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(level=level, format=LOG_FORMAT)
    protect_access_log()
