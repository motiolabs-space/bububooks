"""The access log never holds what the user typed (review finding P0-L7)."""

import logging
import threading
import time
from collections.abc import Iterator

import httpx2
import pytest
import uvicorn

from bububook.core.logging import (
    ACCESS_LOGGER,
    QueryStringFilter,
    configure_logging,
    protect_access_log,
)
from bububook.core.settings import Settings
from bububook.main import create_app

# The format and the argument order Uvicorn uses for one access line.
UVICORN_FORMAT = '%s - "%s %s HTTP/%s" %d'


class _Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())


@pytest.fixture
def access_lines() -> Iterator[list[str]]:
    logger = logging.getLogger(ACCESS_LOGGER)
    collector = _Collector()
    before = (logger.level, list(logger.filters))
    logger.addHandler(collector)
    logger.setLevel(logging.INFO)
    yield collector.lines
    logger.removeHandler(collector)
    logger.setLevel(before[0])
    logger.filters[:] = before[1]


def _record(*args: object, msg: str = UVICORN_FORMAT) -> logging.LogRecord:
    return logging.LogRecord(ACCESS_LOGGER, logging.INFO, __file__, 1, msg, args, None)


def test_the_filter_cuts_the_query_string_and_keeps_the_rest() -> None:
    record = _record("127.0.0.1:5000", "GET", "/api/transactions?search=kopi%20susu", "1.1", 200)
    assert QueryStringFilter().filter(record) is True
    assert record.getMessage() == '127.0.0.1:5000 - "GET /api/transactions HTTP/1.1" 200'


def test_the_filter_leaves_a_line_without_a_query_alone() -> None:
    record = _record("127.0.0.1:5000", "POST", "/api/imports", "1.1", 201)
    QueryStringFilter().filter(record)
    assert record.getMessage() == '127.0.0.1:5000 - "POST /api/imports HTTP/1.1" 201'


def test_the_filter_does_not_depend_on_the_argument_order() -> None:
    record = _record("/api/transactions?search=rahasia", "GET", msg="%s %s")
    QueryStringFilter().filter(record)
    assert "rahasia" not in record.getMessage()
    ready = _record(msg="GET /api/transactions?search=rahasia 200")
    QueryStringFilter().filter(ready)
    assert ready.getMessage() == "GET /api/transactions"


def test_the_filter_is_put_on_the_access_logger_once(access_lines: list[str]) -> None:
    logger = logging.getLogger(ACCESS_LOGGER)
    logger.filters[:] = []
    protect_access_log()
    configure_logging()
    protect_access_log()
    assert [type(item) for item in logger.filters] == [QueryStringFilter]


def test_building_the_app_protects_the_access_log(
    settings: Settings, access_lines: list[str]
) -> None:
    logger = logging.getLogger(ACCESS_LOGGER)
    logger.filters[:] = []
    create_app(settings)
    logger.info(UVICORN_FORMAT, "127.0.0.1:1", "GET", "/api/transactions?search=gaji", "1.1", 200)
    assert access_lines == ['127.0.0.1:1 - "GET /api/transactions HTTP/1.1" 200']


def test_a_real_server_writes_no_search_text_to_its_access_log(
    app_settings: Settings, access_lines: list[str]
) -> None:
    """Uvicorn itself, on a free local port: the line it writes is the one checked."""
    logging.getLogger(ACCESS_LOGGER).filters[:] = []
    config = uvicorn.Config(
        create_app(app_settings), host="127.0.0.1", port=0, log_config=None, access_log=True
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 30
        while not (server.started and server.servers) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started, "the test server did not start"
        port = server.servers[0].sockets[0].getsockname()[1]
        response = httpx2.get(
            f"http://127.0.0.1:{port}/api/transactions",
            params={"search": "warung-rahasia bu tini", "limit": 5},
        )
        assert response.status_code == 200
    finally:
        server.should_exit = True
        thread.join(timeout=30)
    assert any('"GET /api/transactions HTTP/1.1" 200' in line for line in access_lines)
    joined = "\n".join(access_lines)
    assert "rahasia" not in joined
    assert "tini" not in joined
    assert "search" not in joined
    assert "?" not in joined
