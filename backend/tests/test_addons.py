"""The Add-on catalog: `content/addons.json` read by `services/addons.py`."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from bububook.core.settings import REPO_ROOT, Settings
from bububook.services import addons

KEYS = ["karakter", "toko_karakter", "cloud", "tabungan", "deposito", "asuransi", "konsultasi"]


def _write(settings: Settings, entries: Any) -> None:
    settings.content_dir.mkdir(parents=True, exist_ok=True)
    (settings.content_dir / "addons.json").write_text(json.dumps(entries), encoding="utf-8")


def _get(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/addons")
    assert response.status_code == 200, response.text
    body: list[dict[str, Any]] = response.json()
    return body


def test_a_missing_file_is_an_empty_list(client: TestClient) -> None:
    assert _get(client) == []


def test_a_broken_file_is_an_empty_list(client: TestClient, settings: Settings) -> None:
    settings.content_dir.mkdir(parents=True, exist_ok=True)
    (settings.content_dir / "addons.json").write_text("{ bukan json", encoding="utf-8")
    assert _get(client) == []
    (settings.content_dir / "addons.json").write_bytes(b"\xff\xfe\x00")
    assert _get(client) == []
    _write(settings, {"key": "cloud"})
    assert _get(client) == []
    _write(settings, ["bukan objek", 5, None, {"key": 7}, {"tanpa": "key"}])
    assert _get(client) == []


def test_the_shipped_file_gives_one_available_and_six_soon() -> None:
    path = REPO_ROOT / "content" / "addons.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    assert [entry["key"] for entry in entries] == KEYS
    # No address, no partner, no note ships: the owner supplies them.
    assert all(not entry.get(field) for entry in entries for field in ("url", "partner", "note"))

    loaded = addons.load_addons(REPO_ROOT / "content")
    assert [addon.key for addon in loaded] == KEYS
    assert [addon.status for addon in loaded] == ["available"] + ["soon"] * 6
    assert [addon.route for addon in loaded] == ["/karakter"] + [None] * 6
    assert all(addon.url == "" and addon.partner == "" and addon.note == "" for addon in loaded)


def test_a_filled_in_url_turns_an_entry_into_a_link(client: TestClient, settings: Settings) -> None:
    _write(
        settings,
        [
            {"key": "konsultasi", "url": "  https://janji.example/konsultasi  "},
            {"key": "tabungan", "url": "http://bank.example/x", "partner": "  Bank   Contoh "},
            {"key": "cloud", "url": "", "partner": "Awan Contoh", "note": "Sedang  disiapkan"},
        ],
    )
    # Listed in the order of the catalog, not of the file.
    assert _get(client) == [
        {
            "key": "cloud",
            "group": "data",
            "status": "soon",
            "route": None,
            "url": "",
            # No link, so nobody is named as the provider.
            "partner": "",
            "note": "Sedang disiapkan",
        },
        {
            "key": "tabungan",
            "group": "produk",
            "status": "link",
            "route": None,
            "url": "http://bank.example/x",
            "partner": "Bank Contoh",
            "note": "",
        },
        {
            "key": "konsultasi",
            "group": "konsultasi",
            "status": "link",
            "route": None,
            "url": "https://janji.example/konsultasi",
            "partner": "",
            "note": "",
        },
    ]


def test_an_address_the_browser_must_not_open_stays_soon(
    client: TestClient, settings: Settings
) -> None:
    bad = [
        "javascript:alert(1)",
        "data:text/html,x",
        "file:///etc/passwd",
        "ftp://berkas.example/x",
        "//tanpa-skema.example/",
        "https://",
        "bank.example",
        "https://[rusak",
        "https://panjang.example/" + "a" * 500,
        5,
        None,
        ["https://daftar.example/"],
    ]
    for url in bad:
        _write(settings, [{"key": "deposito", "url": url, "partner": "Bank Contoh"}])
        (entry,) = _get(client)
        assert (entry["status"], entry["url"], entry["partner"]) == ("soon", "", ""), url


def test_unknown_and_repeated_keys_are_ignored(client: TestClient, settings: Settings) -> None:
    _write(
        settings,
        [
            {"key": "pinjaman", "url": "https://lain.example/"},
            {"key": "Asuransi", "url": "https://lain.example/"},
            {"key": "asuransi", "url": "https://satu.example/"},
            {"key": "asuransi", "url": "https://dua.example/"},
        ],
    )
    assert [(entry["key"], entry["url"]) for entry in _get(client)] == [
        ("asuransi", "https://satu.example/")
    ]


def test_the_file_cannot_change_the_internal_feature_or_the_texts(
    client: TestClient, settings: Settings
) -> None:
    _write(
        settings,
        [
            {
                "key": "karakter",
                "url": "https://lain.example/",
                "partner": "Pihak Lain",
                "route": "/pengaturan",
                "status": "soon",
                "title": "Judul lain",
                "description": "Deskripsi lain",
            }
        ],
    )
    assert _get(client) == [
        {
            "key": "karakter",
            "group": "karakter",
            "status": "available",
            "route": "/karakter",
            "url": "",
            "partner": "",
            "note": "",
        }
    ]


def test_partner_and_note_are_bounded(tmp_path: Path) -> None:
    (tmp_path / "addons.json").write_text(
        json.dumps(
            [
                {
                    "key": "asuransi",
                    "url": "https://polis.example/",
                    "partner": "P" * 1000,
                    "note": "c" * 1000,
                },
                {"key": "cloud", "note": 12},
            ]
        ),
        encoding="utf-8",
    )
    # conftest refuses every connection that leaves this machine, so a call to a
    # partner would fail this test.
    cloud, asuransi = addons.load_addons(tmp_path)
    assert len(asuransi.partner) == addons.MAX_TEXT
    assert len(asuransi.note) == addons.MAX_TEXT
    assert cloud.note == ""
