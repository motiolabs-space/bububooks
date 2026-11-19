"""Host and Origin checks (Phase 7 M2): DNS rebinding cannot read the API or the backup."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from bububook.core.hosts import MSG_HOST_REFUSED, MSG_ORIGIN_REFUSED, allowed_hosts, host_name
from bububook.core.settings import Settings
from bububook.main import create_app
from tests.local_client import LOCAL_URL, local_client

ACCOUNT = {"name": "Dompet", "type": "cash"}


@pytest.fixture
def open_client(app_settings: Settings) -> Iterator[TestClient]:
    """An install behind a reverse proxy that checks names itself."""
    app_settings.allowed_hosts = "*"
    with local_client(create_app(app_settings)) as test_client:
        yield test_client


@pytest.fixture
def named_client(app_settings: Settings) -> Iterator[TestClient]:
    app_settings.allowed_hosts = " Buku.Example.com , keuangan.example.org:443 "
    with local_client(create_app(app_settings)) as test_client:
        yield test_client


def test_the_test_client_calls_the_app_under_a_local_name(client: TestClient) -> None:
    assert str(client.base_url) == LOCAL_URL
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize(
    "host",
    ["localhost", "localhost:8787", "127.0.0.1", "127.0.0.1:18787", "[::1]", "[::1]:8787"],
)
def test_local_names_are_served_on_any_port(client: TestClient, host: str) -> None:
    assert client.get("/api/health", headers={"Host": host}).status_code == 200
    assert client.get("/api/backup", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:8787",
        "testserver",
        "127.0.0.1.evil.example",
        "localhost.evil.example",
        "evil.example:127.0.0.1",
        "192.168.1.20:8787",
        "[::2]",
        "",
    ],
)
def test_a_foreign_host_gets_400_and_nothing_else(client: TestClient, host: str) -> None:
    for path in ("/api/backup", "/api/health", "/api/transactions", "/", "/transaksi"):
        response = client.get(path, headers={"Host": host})
        assert response.status_code == 400, (host, path)
        assert response.json() == {"detail": MSG_HOST_REFUSED}
    refused = client.post("/api/accounts", json=ACCOUNT, headers={"Host": host})
    assert refused.status_code == 400
    assert client.get("/api/accounts").json() == []


def test_the_backup_cannot_be_read_under_a_rebound_name(client: TestClient) -> None:
    response = client.get("/api/backup", headers={"Host": "evil.example:8787"})
    assert response.status_code == 400
    assert b"SQLite format 3" not in response.content


def test_names_from_the_setting_are_served_too(named_client: TestClient) -> None:
    for host in ("buku.example.com", "BUKU.example.com:8443", "keuangan.example.org", "localhost"):
        assert named_client.get("/api/health", headers={"Host": host}).status_code == 200, host
    for host in ("example.com", "evil.buku.example.com", "buku.example.com.evil.example"):
        assert named_client.get("/api/health", headers={"Host": host}).status_code == 400, host


def test_the_wildcard_allows_every_name(open_client: TestClient) -> None:
    assert open_client.get("/api/health", headers={"Host": "apa.saja.example"}).status_code == 200
    created = open_client.post(
        "/api/accounts",
        json=ACCOUNT,
        headers={"Host": "apa.saja.example", "Origin": "https://apa.saja.example"},
    )
    assert created.status_code == 201


def test_the_address_the_app_listens_on_is_served(app_settings: Settings) -> None:
    app_settings.host = "10.8.0.1"
    with local_client(create_app(app_settings)) as test_client:
        assert test_client.get("/api/health", headers={"Host": "10.8.0.1:8787"}).status_code == 200
        assert test_client.get("/api/health", headers={"Host": "10.8.0.2:8787"}).status_code == 400


def test_listening_on_every_interface_allows_no_extra_name(app_settings: Settings) -> None:
    app_settings.host = "0.0.0.0"
    with local_client(create_app(app_settings)) as test_client:
        assert test_client.get("/api/health", headers={"Host": "127.0.0.1:8787"}).status_code == 200
        assert test_client.get("/api/health", headers={"Host": "0.0.0.0:8787"}).status_code == 400
        assert test_client.get("/api/health", headers={"Host": "vps.example"}).status_code == 400


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "http://evil.example:8787",
        "null",
        "",
        "http://localhost.evil.example",
    ],
)
def test_a_change_from_another_site_gets_403(client: TestClient, origin: str) -> None:
    for method, path in (
        ("POST", "/api/accounts"),
        ("PATCH", "/api/accounts/1"),
        ("PUT", "/api/transactions/1/allocation"),
        ("DELETE", "/api/accounts/1"),
    ):
        response = client.request(method, path, json=ACCOUNT, headers={"Origin": origin})
        assert response.status_code == 403, (method, origin)
        assert response.json() == {"detail": MSG_ORIGIN_REFUSED}
    assert client.get("/api/accounts").json() == []


@pytest.mark.parametrize(
    "origin",
    ["http://127.0.0.1:8787", "http://localhost:5173", "http://[::1]:8787", "HTTP://LOCALHOST"],
)
def test_a_change_from_the_app_itself_is_served(client: TestClient, origin: str) -> None:
    created = client.post("/api/accounts", json=ACCOUNT, headers={"Origin": origin})
    assert created.status_code == 201, origin


def test_a_change_without_an_origin_header_is_served(client: TestClient) -> None:
    # Command-line tools and the scripts in scripts/e2e send none.
    assert client.post("/api/accounts", json=ACCOUNT).status_code == 201


def test_reading_is_not_stopped_by_a_foreign_origin(client: TestClient) -> None:
    # The browser keeps the answer from the other site (no CORS header is ever sent).
    response = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_an_origin_named_in_the_setting_may_change_things(named_client: TestClient) -> None:
    headers = {"Host": "buku.example.com", "Origin": "https://buku.example.com"}
    assert named_client.post("/api/accounts", json=ACCOUNT, headers=headers).status_code == 201
    headers["Origin"] = "https://lain.example.com"
    assert named_client.post("/api/accounts", json=ACCOUNT, headers=headers).status_code == 403


def test_host_names_are_read_without_port_and_case() -> None:
    assert host_name("Example.COM:8787") == "example.com"
    assert host_name("example.com.") == "example.com"
    assert host_name("[::1]:8787") == "[::1]"
    assert host_name("[::1") == ""
    assert host_name("fd00::1") == "[fd00::1]"
    assert allowed_hosts() == {"localhost", "127.0.0.1", "[::1]"}
    assert allowed_hosts("a.example, ,B.example:443", "::") == {
        "localhost",
        "127.0.0.1",
        "[::1]",
        "a.example",
        "b.example",
    }
    assert "*" in allowed_hosts("a.example,*")


def test_the_setting_is_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUBU_ALLOWED_HOSTS", "buku.example.com")
    assert Settings(_env_file=None).allowed_hosts == "buku.example.com"
    monkeypatch.delenv("BUBU_ALLOWED_HOSTS")
    assert Settings(_env_file=None).allowed_hosts == ""
