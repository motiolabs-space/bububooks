"""Transactions list and inline edits, rules, and the categorize endpoint."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from bububook.ai import AIConfigError
from bububook.ai.base import AIError
from bububook.core.settings import Settings
from bububook.main import create_app
from tests.import_fixtures import SIMPLE_CSV, FakeExtractor
from tests.local_client import local_client

SECOND_CSV = """Tanggal,Keterangan,Jumlah
05/03/2026,Toko Serba Ada 0091,-75000
06/03/2026,Toko Serba Ada 0092,-80000
07/03/2026,Bengkel Contoh,-120000
"""


def _upload(client: TestClient, name: str, content: str, **data: str) -> dict[str, Any]:
    response = client.post("/api/imports", files={"file": (name, content.encode())}, data=data)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _category(client: TestClient, name: str) -> int:
    for category in client.get("/api/categories").json():
        if category["name"] == name:
            return int(category["id"])
    raise AssertionError(name)


def _items(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    response = client.get("/api/transactions", params=params)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _by_description(client: TestClient) -> dict[str, dict[str, Any]]:
    return {item["description"]: item for item in _items(client)}


@pytest.fixture
def filled(client: TestClient) -> TestClient:
    _upload(client, "mutasi.csv", SIMPLE_CSV)
    _upload(client, "maret.csv", SECOND_CSV)
    return client


# --- list ---------------------------------------------------------------------------------


def test_list_is_newest_first_with_a_total(filled: TestClient) -> None:
    body = filled.get("/api/transactions", params={"limit": 2}).json()
    assert body["total"] == 7
    assert (body["limit"], body["offset"]) == (2, 0)
    assert [item["description"] for item in body["items"]] == [
        "Bengkel Contoh",
        "Toko Serba Ada 0092",
    ]
    first = body["items"][0]
    assert first["amount"] == -120000
    assert first["type"] == "pengeluaran"
    assert first["scope"] == "pribadi"
    assert first["is_emergency"] is False
    page_two = filled.get("/api/transactions", params={"limit": 2, "offset": 2}).json()
    assert [item["description"] for item in page_two["items"]] == [
        "Toko Serba Ada 0091",
        "Parkir Contoh",
    ]


def test_imported_rows_arrive_categorized(filled: TestClient) -> None:
    rows = _by_description(filled)
    assert rows["Kopi Contoh"]["category_id"] == _category(filled, "Jajan & Kopi")
    assert rows["Kopi Contoh"]["categorized_by"] == "rule"
    assert rows["Gaji Contoh"]["category_id"] == _category(filled, "Gaji")
    assert rows["Bengkel Contoh"]["category_id"] == _category(filled, "Lainnya")
    assert rows["Bengkel Contoh"]["categorized_by"] is None


def test_filters(filled: TestClient) -> None:
    account = filled.post("/api/accounts", json={"name": "Dompet", "type": "cash"}).json()["id"]
    assert len(_items(filled, month="2026-02")) == 4
    assert len(_items(filled, month="2026-03")) == 3
    assert _items(filled, month="2025-12") == []
    assert _items(filled, account=account) == []
    assert [item["description"] for item in _items(filled, search="serba ADA")] == [
        "Toko Serba Ada 0092",
        "Toko Serba Ada 0091",
    ]
    assert _items(filled, search="100%") == []
    assert _items(filled, search="_oko") == []
    # A parent category also lists what sits in its subcategories.
    food = _items(filled, category=_category(filled, "Makanan & Minuman"))
    assert [item["description"] for item in food] == ["Kopi Contoh"]
    assert _items(filled, scope="bisnis") == []
    assert len(_items(filled, scope="pribadi")) == 7


@pytest.mark.parametrize(
    "params",
    [
        {"month": "2026-13"},
        {"month": "maret"},
        {"month": "0000-01"},
        {"scope": "kantor"},
        {"limit": 0},
        {"limit": 100000},
        {"offset": -1},
        {"account": 0},
    ],
)
def test_bad_filters_are_rejected(client: TestClient, params: dict[str, Any]) -> None:
    assert client.get("/api/transactions", params=params).status_code == 422


def test_get_one_and_unknown(filled: TestClient) -> None:
    row = _by_description(filled)["Kopi Contoh"]
    assert filled.get(f"/api/transactions/{row['id']}").json() == row
    assert filled.get("/api/transactions/99999").status_code == 404
    assert filled.patch("/api/transactions/99999", json={"scope": "bisnis"}).status_code == 404


# --- correction to rule -------------------------------------------------------------------


def test_a_correction_offers_a_rule_and_the_rule_reaches_existing_rows(
    filled: TestClient,
) -> None:
    rows = _by_description(filled)
    household = _category(filled, "Kebutuhan Rumah")

    patched = filled.patch(
        f"/api/transactions/{rows['Toko Serba Ada 0091']['id']}", json={"category_id": household}
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert (body["category_id"], body["categorized_by"], body["confidence"]) == (
        household,
        "user",
        1.0,
    )
    suggestion = body["rule_suggestion"]
    assert suggestion == {"pattern": "toko serba ada", "category_id": household, "scope": None}

    created = filled.post("/api/rules", json=suggestion)
    assert created.status_code == 201, created.text
    assert created.json()["pattern"] == "toko serba ada"
    assert created.json()["applied_count"] == 1  # the other row; the corrected one is the user's

    rows = _by_description(filled)
    assert rows["Toko Serba Ada 0092"]["category_id"] == household
    assert rows["Toko Serba Ada 0092"]["categorized_by"] == "rule"
    assert rows["Toko Serba Ada 0091"]["categorized_by"] == "user"
    assert rows["Bengkel Contoh"]["category_id"] == _category(filled, "Lainnya")

    # Rows imported later follow the rule too.
    later = "Tanggal,Keterangan,Jumlah\n01/04/2026,TOKO SERBA ADA 0100,-5000\n"
    _upload(filled, "april.csv", later)
    assert _by_description(filled)["TOKO SERBA ADA 0100"]["category_id"] == household

    # Correcting a row the rules already put there offers nothing new.
    again = filled.patch(
        f"/api/transactions/{rows['Toko Serba Ada 0092']['id']}",
        json={"category_id": _category(filled, "Hiburan")},
    ).json()
    assert again["rule_suggestion"]["category_id"] == _category(filled, "Hiburan")
    same = filled.patch(
        f"/api/transactions/{rows['Toko Serba Ada 0092']['id']}", json={"category_id": household}
    ).json()
    assert same["rule_suggestion"] is None


def test_scope_and_emergency_edits_do_not_claim_the_category(filled: TestClient) -> None:
    row = _by_description(filled)["Kopi Contoh"]
    body = filled.patch(
        f"/api/transactions/{row['id']}", json={"scope": "keluarga", "is_emergency": True}
    ).json()
    assert (body["scope"], body["is_emergency"]) == ("keluarga", True)
    assert body["categorized_by"] == "rule"
    assert body["rule_suggestion"] is None


def test_clearing_a_category_hands_the_row_back(filled: TestClient) -> None:
    row = _by_description(filled)["Kopi Contoh"]
    cleared = filled.patch(f"/api/transactions/{row['id']}", json={"category_id": None}).json()
    assert (cleared["category_id"], cleared["categorized_by"]) == (None, None)
    result = filled.post("/api/categorize").json()
    assert result["by_keyword"] == 1
    assert _by_description(filled)["Kopi Contoh"]["category_id"] == row["category_id"]


def test_invalid_edits(filled: TestClient) -> None:
    rows = _by_description(filled)
    expense, income = rows["Kopi Contoh"]["id"], rows["Gaji Contoh"]["id"]
    salary = _category(filled, "Gaji")
    cases: list[tuple[int, dict[str, Any]]] = [
        (expense, {"category_id": 99999}),
        (expense, {"category_id": salary}),  # an income category on an expense
        (income, {"category_id": _category(filled, "Hiburan")}),
        (expense, {"scope": None}),
        (expense, {"scope": "kantor"}),
        (expense, {"is_emergency": None}),
        (expense, {"amount": 0}),
        (expense, {"amount": 1500.5}),
        (expense, {"amount": "1500"}),
        (expense, {"date": None}),
        (expense, {"merchant": "x"}),
    ]
    for transaction_id, payload in cases:
        response = filled.patch(f"/api/transactions/{transaction_id}", json=payload)
        assert response.status_code == 422, payload
    transfer = filled.patch(
        f"/api/transactions/{income}", json={"category_id": _category(filled, "Tarik Tunai")}
    )
    assert transfer.status_code == 200


# --- rules --------------------------------------------------------------------------------


def test_rules_crud(filled: TestClient) -> None:
    hobby = _category(filled, "Hiburan")
    assert filled.get("/api/rules").json() == []
    low = filled.post(
        "/api/rules", json={"pattern": "bengkel", "category_id": hobby, "scope": "bisnis"}
    )
    assert low.status_code == 201, low.text
    assert low.json()["applied_count"] == 1
    high = filled.post(
        "/api/rules",
        json={
            "pattern": r"^parkir\s",
            "is_regex": True,
            "category_id": hobby,
            "priority": 10,
            "apply_to_existing": False,
        },
    )
    assert high.json()["applied_count"] == 0
    assert [rule["pattern"] for rule in filled.get("/api/rules").json()] == [
        r"^parkir\s",
        "bengkel",
    ]
    rows = _by_description(filled)
    assert (rows["Bengkel Contoh"]["category_id"], rows["Bengkel Contoh"]["scope"]) == (
        hobby,
        "bisnis",
    )
    assert rows["Parkir Contoh"]["category_id"] == _category(filled, "Parkir & Tol")

    assert filled.delete(f"/api/rules/{low.json()['id']}").status_code == 204
    assert filled.delete(f"/api/rules/{low.json()['id']}").status_code == 404
    # What the rule categorized stays as it is.
    assert _by_description(filled)["Bengkel Contoh"]["category_id"] == hobby


def test_invalid_rules(client: TestClient) -> None:
    hobby = _category(client, "Hiburan")
    bad: list[dict[str, Any]] = [
        {"pattern": "(rusak", "is_regex": True, "category_id": hobby},
        {"pattern": " ", "category_id": hobby},
        {"pattern": "kopi", "category_id": 99999},
        {"pattern": "kopi"},
        {"pattern": "kopi", "category_id": hobby, "scope": "kantor"},
        {"pattern": "kopi", "category_id": hobby, "warna": "merah"},
    ]
    for payload in bad:
        assert client.post("/api/rules", json=payload).status_code == 422, payload
    assert client.post("/api/rules", json={"pattern": "Kopi Enak", "category_id": hobby}).is_success
    duplicate = client.post("/api/rules", json={"pattern": "kopi  ENAK", "category_id": hobby})
    assert duplicate.status_code == 409
    assert client.delete(f"/api/categories/{hobby}").status_code == 409


# --- categorize endpoint and the provider of the app --------------------------------------


def test_categorize_endpoint_uses_the_provider_of_the_app(filled: TestClient) -> None:
    ai = FakeExtractor(suggest={"bengkel": _category(filled, "Transportasi")})
    filled.app.state.ai = ai  # type: ignore[attr-defined]

    local = filled.post("/api/categorize", json={"use_ai": False}).json()
    assert (local["examined"], local["by_ai"], local["fallback"]) == (4, 0, 4)
    assert ai.batches == []

    result = filled.post("/api/categorize").json()
    assert (result["examined"], result["by_ai"], result["fallback"]) == (4, 1, 3)
    assert result["ai_error"] is None
    row = _by_description(filled)["Bengkel Contoh"]
    assert (row["category_id"], row["categorized_by"]) == (
        _category(filled, "Transportasi"),
        "ai",
    )

    everything = filled.post("/api/categorize", json={"mode": "all", "use_ai": False}).json()
    assert everything["examined"] == 7
    assert filled.post("/api/categorize", json={"mode": "semua"}).status_code == 422


def test_an_ai_failure_is_reported_not_raised(filled: TestClient) -> None:
    filled.app.state.ai = FakeExtractor(error=AIError("Tidak bisa terhubung ke AI."))  # type: ignore[attr-defined]
    response = filled.post("/api/categorize")
    assert response.status_code == 200
    assert response.json()["ai_error"] == "Tidak bisa terhubung ke AI."
    assert response.json()["fallback"] == 4


def test_upload_and_mapping_use_the_provider_of_the_app(client: TestClient) -> None:
    ai = FakeExtractor(suggest={"bengkel": _category(client, "Transportasi")})
    client.app.state.ai = ai  # type: ignore[attr-defined]
    _upload(client, "maret.csv", SECOND_CSV)
    assert _by_description(client)["Bengkel Contoh"]["categorized_by"] == "ai"

    unsigned = "Tanggal,Keterangan,Jumlah\n01/05/2026,Bengkel Motor,90000\n"
    waiting = _upload(client, "mei.csv", unsigned)
    assert waiting["needs_mapping"] is True
    preview = client.get(f"/api/imports/{waiting['id']}/preview").json()
    confirmed = client.post(
        f"/api/imports/{waiting['id']}/mapping", json={"mapping": preview["mapping"]}
    )
    assert confirmed.status_code == 200, confirmed.text
    assert "Bengkel Motor" in _by_description(client)
    assert sum(len(batch) for batch in ai.batches) >= 2


def test_the_default_app_has_the_none_provider(client: TestClient) -> None:
    ai = client.app.state.ai  # type: ignore[attr-defined]
    assert (ai.name, ai.enabled) == ("none", False)


@pytest.mark.parametrize("provider", ["anthropic", "ollama"])
def test_the_app_does_not_start_with_a_provider_but_no_model(
    settings: Settings, provider: str
) -> None:
    broken = settings.model_copy(
        update={"ai_provider": provider, "anthropic_api_key": SecretStr("test-key")}
    )
    with pytest.raises(AIConfigError) as excinfo, local_client(create_app(broken)):
        pass
    assert "BUBU_AI_MODEL" in excinfo.value.message


def test_the_app_starts_with_a_configured_provider_without_calling_it(settings: Settings) -> None:
    configured = settings.model_copy(update={"ai_provider": "ollama", "ai_model": "model-contoh"})
    with local_client(create_app(configured)) as client:
        assert client.app.state.ai.name == "ollama"  # type: ignore[attr-defined]
        assert client.get("/api/health").status_code == 200


# --- review fixes -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "pattern",
    [r"(\w+\s?)+$", r"(a+)+", r"a{99999999999}", r".*.*.*x", "x" * 101],
)
def test_a_regex_rule_that_could_hang_the_app_is_rejected(filled: TestClient, pattern: str) -> None:
    hobby = _category(filled, "Hiburan")
    response = filled.post(
        "/api/rules", json={"pattern": pattern, "is_regex": True, "category_id": hobby}
    )
    assert response.status_code == 422, response.text
    assert response.json()["detail"].startswith("Pola regex")
    assert filled.get("/api/rules").json() == []
    # Nothing is stuck: imports and edits still answer.
    row = _by_description(filled)["Kopi Contoh"]
    assert filled.patch(f"/api/transactions/{row['id']}", json={"category_id": hobby}).is_success
    # As plain text the same pattern is harmless.
    plain = filled.post("/api/rules", json={"pattern": pattern, "category_id": hobby})
    assert plain.status_code == 201, plain.text


def test_a_scope_edit_holds_against_a_later_rule(filled: TestClient) -> None:
    hobby = _category(filled, "Hiburan")
    rows = _by_description(filled)
    mine, theirs = rows["Bengkel Contoh"], rows["Toko Serba Ada 0091"]
    edited = filled.patch(f"/api/transactions/{mine['id']}", json={"scope": "keluarga"}).json()
    assert (edited["scope"], edited["categorized_by"]) == ("keluarga", mine["categorized_by"])

    for pattern in ("bengkel", "toko serba"):
        created = filled.post(
            "/api/rules", json={"pattern": pattern, "category_id": hobby, "scope": "bisnis"}
        )
        assert created.status_code == 201, created.text
    filled.post("/api/categorize", json={"mode": "all", "use_ai": False})

    rows = _by_description(filled)
    assert (rows["Bengkel Contoh"]["category_id"], rows["Bengkel Contoh"]["scope"]) == (
        hobby,
        "keluarga",
    )
    assert (theirs["scope"], rows["Toko Serba Ada 0091"]["scope"]) == ("pribadi", "bisnis")


# --- a record saved with "Otomatis" (E2E round 2, C2) --------------------------------------


def _record(client: TestClient, description: str, amount: int, kind: str = "pengeluaran") -> Any:
    response = client.post(
        "/api/transactions",
        json={"date": "2026-03-10", "type": kind, "amount": amount, "description": description},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_record_without_a_category_is_categorized_before_the_answer(client: TestClient) -> None:
    zakat = _category(client, "Zakat")
    rule = {"pattern": "kopi pagi", "category_id": zakat, "scope": "bisnis"}
    assert client.post("/api/rules", json=rule).status_code == 201

    by_rule = _record(client, "Kopi pagi", 48_000)
    assert (by_rule["category_id"], by_rule["categorized_by"]) == (zakat, "rule")
    # The scope picked on the form holds against the scope of the rule.
    assert by_rule["scope"] == "pribadi"
    by_keyword = _record(client, "Bayar parkir", 5_000)
    assert by_keyword["categorized_by"] == "rule"
    assert by_keyword["category_id"] == _category(client, "Parkir & Tol")
    nothing = _record(client, "Zzz qqq", 7_000)
    assert (nothing["category_id"], nothing["categorized_by"]) == (
        _category(client, "Lainnya"),
        None,
    )
    income = _record(client, "Zzz qqq", 9_000, "pemasukan")
    assert income["category_id"] == _category(client, "Pemasukan Lainnya")

    # The ledger followed the category: Zakat draws from Uang Emas, the others from Merah.
    funds = {
        fund["key"]: fund
        for fund in client.get("/api/funds/summary", params={"month": "2026-03"}).json()["funds"]
    }
    assert funds["emas"]["used"] == 48_000
    assert funds["merah"]["used"] == 12_000
    assert by_rule["fund_id"] != by_keyword["fund_id"]


def test_a_record_with_a_category_or_a_deposit_is_left_alone(client: TestClient) -> None:
    hiburan = _category(client, "Hiburan")
    response = client.post(
        "/api/transactions",
        json={
            "date": "2026-03-10",
            "type": "pengeluaran",
            "amount": 5_000,
            "description": "Bayar parkir",
            "category_id": hiburan,
        },
    )
    assert (response.json()["category_id"], response.json()["categorized_by"]) == (hiburan, "user")
    deposit = client.post(
        "/api/transactions",
        json={
            "date": "2026-03-10",
            "type": "setoran",
            "amount": 5_000,
            "description": "Bayar parkir",
            "fund_key": "biru",
        },
    )
    assert deposit.status_code == 201, deposit.text
    assert deposit.json()["category_id"] is None


def test_a_record_asks_the_ai_about_itself_only(filled: TestClient) -> None:
    ai = FakeExtractor(suggest={"serba": _category(filled, "Kebutuhan Rumah")})
    filled.app.state.ai = ai  # type: ignore[attr-defined]
    row = _record(filled, "Toko serba baru", 30_000)
    assert (row["category_id"], row["categorized_by"]) == (
        _category(filled, "Kebutuhan Rumah"),
        "ai",
    )
    # The four imported rows that wait in the fallback were not sent along.
    assert [len(batch) for batch in ai.batches] == [1]
    # A rule or a keyword answers first, and then nothing leaves the machine.
    _record(filled, "Bayar parkir", 5_000)
    assert len(ai.batches) == 1


def test_a_record_is_saved_when_the_ai_fails(client: TestClient) -> None:
    client.app.state.ai = FakeExtractor(error=AIError("Tidak bisa terhubung ke AI."))  # type: ignore[attr-defined]
    row = _record(client, "Zzz qqq", 7_000)
    assert (row["category_id"], row["categorized_by"]) == (_category(client, "Lainnya"), None)
