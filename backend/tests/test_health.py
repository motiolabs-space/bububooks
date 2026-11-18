from pathlib import Path

from fastapi.testclient import TestClient

from bububook import __version__


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "bububook"
    assert body["version"] == __version__
    assert body["ai_provider"] == "none"
    assert body["frontend_built"] is False


def test_health_reports_built_frontend(built_frontend: Path, client: TestClient) -> None:
    assert client.get("/api/health").json()["frontend_built"] is True


def test_unknown_api_path_is_json_404(built_frontend: Path, client: TestClient) -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_swagger_page_is_off_but_schema_is_served(client: TestClient) -> None:
    # The Swagger page would load scripts from a CDN; the app must work offline.
    docs = client.get("/api/docs")
    assert docs.status_code == 404
    assert docs.headers["content-type"].startswith("application/json")
    schema = client.get("/api/openapi.json")
    assert schema.status_code == 200
    assert "/api/accounts" in schema.json()["paths"]
