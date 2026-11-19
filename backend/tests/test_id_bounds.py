"""An id that no database integer can hold is refused before it reaches a query."""

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

TOO_LARGE = (2_147_483_648, 99999999999999999999)
ID_PARAMETER = re.compile(r"\{(\w+_id)\}")


def _operations_with_an_id(client: TestClient) -> list[tuple[str, str, dict[str, Any]]]:
    """Every (method, path, operation) of the API whose path holds a numeric id."""
    paths = client.get("/api/openapi.json").json()["paths"]
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path, operations in paths.items():
        if ID_PARAMETER.search(path):
            found.extend((method, path, operation) for method, operation in operations.items())
    return found


def test_every_id_in_a_path_is_bounded(client: TestClient) -> None:
    operations = _operations_with_an_id(client)
    assert len(operations) >= 20
    for method, path, operation in operations:
        for parameter in operation["parameters"]:
            if parameter["in"] != "path":
                continue
            schema = parameter["schema"]
            assert schema["type"] == "integer", f"{method} {path}"
            assert schema.get("minimum") == 1, f"{method} {path}"
            assert schema.get("maximum") == 2_147_483_647, f"{method} {path}"


@pytest.mark.parametrize("huge", TOO_LARGE)
def test_an_id_outside_the_integer_range_is_never_a_500(client: TestClient, huge: int) -> None:
    operations = _operations_with_an_id(client)
    assert len(operations) >= 20
    for method, path, _ in operations:
        url = ID_PARAMETER.sub(str(huge), path)
        response = client.request(method.upper(), url, json={})
        assert response.status_code in (404, 422), f"{method} {path}: {response.status_code}"


def test_zero_and_negative_ids_are_refused(client: TestClient) -> None:
    for url in ("/api/accounts/0", "/api/categories/-1", "/api/transactions/0"):
        assert client.get(url).status_code == 422, url


@pytest.mark.parametrize("huge", TOO_LARGE)
def test_a_parent_id_outside_the_integer_range_is_refused(client: TestClient, huge: int) -> None:
    created = client.post(
        "/api/categories", json={"name": "Jajan", "kind": "pengeluaran", "parent_id": huge}
    )
    assert created.status_code == 422
    category = client.get("/api/categories").json()[0]
    moved = client.patch(f"/api/categories/{category['id']}", json={"parent_id": huge})
    assert moved.status_code == 422
