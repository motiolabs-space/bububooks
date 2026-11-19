from pathlib import Path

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


def test_path_traversal_is_blocked(built_frontend: Path, client: TestClient) -> None:
    secret = built_frontend.parent / "secret.txt"
    secret.write_text("rahasia", encoding="utf-8")
    assert _resolve_static_file(built_frontend, "../secret.txt") is None
    response = client.get("/..%2Fsecret.txt")
    assert "rahasia" not in response.text
