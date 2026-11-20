from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bububook.main import _resolve_static_file


def test_placeholder_when_frontend_not_built(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Tampilan belum dibangun" in response.text


def test_serves_index(built_frontend: Path, client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert '<div id="root">' in response.text


def test_shell_is_never_served_from_a_stale_cache(built_frontend: Path, client: TestClient) -> None:
    # The shell names the hashed bundle; a cached shell keeps loading the old app after an update.
    for path in ("/", "/index.html", "/transaksi", "/rencana/1"):
        assert client.get(path).headers.get("cache-control") == "no-cache", path


def test_serves_static_asset(built_frontend: Path, client: TestClient) -> None:
    response = client.get("/assets/app.js")
    assert response.status_code == 200
    assert "bubu" in response.text


def test_spa_fallback_for_client_routes(built_frontend: Path, client: TestClient) -> None:
    response = client.get("/transaksi")
    assert response.status_code == 200
    assert '<div id="root">' in response.text


def test_missing_static_file_is_a_404_not_shell(built_frontend: Path, client: TestClient) -> None:
    for path in ("/assets/nope.js", "/assets/old-hash", "/favicon.ico", "/gambar/logo.png"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert '<div id="root">' not in response.text, path
    # Client routes have no file extension and still get the shell.
    for path in ("/transaksi", "/rencana/1", "/kategori"):
        assert client.get(path).status_code == 200, path


SHELL = '<!doctype html><html lang="id"><body><div id="root"></div></body></html>'


@pytest.mark.parametrize(
    "path",
    [
        "/..%2Fsecret.txt",
        "/%2e%2e/secret.txt",
        "/%2e%2e%2fsecret.txt",
        "/..%5Csecret.txt",
        "/assets/..%2F..%2Fsecret.txt",
        "/assets/%2e%2e/%2e%2e/secret.txt",
        "/..%2F..%2Fsecret.txt",
        "//secret.txt",
    ],
)
def test_path_traversal_is_blocked(built_frontend: Path, client: TestClient, path: str) -> None:
    secret = built_frontend.parent / "secret.txt"
    secret.write_text("rahasia", encoding="utf-8")
    assert _resolve_static_file(built_frontend, "../secret.txt") is None
    response = client.get(path)
    # A file that is not inside the build is a 404; nothing but the shell may come back.
    assert response.status_code in (200, 404), path
    assert "rahasia" not in response.text
    if response.status_code == 200:
        assert response.text == SHELL


def test_an_absolute_path_is_not_served(built_frontend: Path, client: TestClient) -> None:
    secret = built_frontend.parent / "secret.txt"
    secret.write_text("rahasia", encoding="utf-8")
    absolute = secret.resolve().as_posix()
    assert _resolve_static_file(built_frontend, absolute) is None
    assert _resolve_static_file(built_frontend, str(secret.resolve())) is None
    for path in (f"/{absolute}", f"//{absolute}", "/" + absolute.replace(":", "%3A")):
        response = client.get(path)
        assert response.status_code == 404, path
        assert "rahasia" not in response.text


def test_head_is_answered_like_get_without_a_body(built_frontend: Path, client: TestClient) -> None:
    # `curl -I` and uptime checkers (P0-L11).
    for path in ("/", "/transaksi", "/assets/app.js"):
        response = client.head(path)
        assert response.status_code == 200, path
        assert response.content == b""
    assert client.head("/").headers["content-type"].startswith("text/html")
    assert client.head("/assets/nope.js").status_code == 404
    assert client.head("/api/tidak-ada").status_code == 404


def test_head_without_a_built_frontend(client: TestClient) -> None:
    assert client.head("/").status_code == 200
