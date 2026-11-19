"""Mascot packs: the loader, the `bubu` pack, the API, and the asset endpoint."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bububook.core.settings import REPO_ROOT, Settings
from bububook.main import create_app
from bububook.services import mascots
from tests.ledger_fixtures import expense, income, pin_today
from tests.local_client import local_client

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle cx="4" cy="4" r="3"/></svg>'
)
MOODS = ("senang", "sedih", "marah")


def _pack(
    folder: Path,
    pack_id: str,
    *,
    assets: dict[str, str] | None = None,
    files: dict[str, str] | None = None,
    **manifest: Any,
) -> Path:
    """Write a pack. By default: the three moods as SVG files and nothing else."""
    root = folder / pack_id
    root.mkdir(parents=True)
    if assets is None:
        assets = {mood: f"{mood}.svg" for mood in MOODS}
    if files is None:
        files = {name: SVG for name in assets.values() if "/" not in name and ".." not in name}
    for name, content in files.items():
        (root / name).write_text(content, encoding="utf-8")
    data = {"name": pack_id.title(), "author": "Komunitas", "assets": assets, **manifest}
    (root / mascots.MANIFEST_NAME).write_text(json.dumps(data), encoding="utf-8")
    return root


@pytest.fixture
def packs_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "mascots"
    folder.mkdir()
    return folder


@pytest.fixture
def pack_client(app_settings: Settings, packs_dir: Path) -> Iterator[TestClient]:
    """An app that reads its packs from a folder the test fills."""
    custom = app_settings.model_copy(update={"mascots_dir": packs_dir})
    with local_client(create_app(custom)) as test_client:
        pin_today(test_client)
        yield test_client


# --- the pack that ships ------------------------------------------------------------------


def test_the_bubu_pack_ships_with_real_artwork() -> None:
    pack = mascots.load_pack(REPO_ROOT / "mascots", "bubu")
    assert pack is not None
    assert pack.name == "Bubu"
    assert pack.assets == {
        "senang": "bubu-senang.webp",
        # There is no "sedih" artwork: the hungry cat stands in (docs/DESIGN_NOTES.md).
        "sedih": "bubu-lapar.webp",
        "marah": "bubu-marah.webp",
        "peduli": "bubu-peduli.webp",
        "waspada": "bubu-waspada.webp",
        "santai": "bubu-santai.webp",
        "hero": "bubu-hero.webp",
        "avatar": "bubu-avatar.webp",
    }
    for name in pack.assets.values():
        # WebP: a RIFF container.
        assert (pack.folder / name).read_bytes()[:4] == b"RIFF", name
    for mood in MOODS:
        assert pack.messages[mood]
    for lines in pack.messages.values():
        for line in lines:
            assert "ferra" not in line.lower()


def test_mascots_endpoint_lists_the_active_pack(client: TestClient) -> None:
    body = client.get("/api/mascots").json()
    assert body["active"] == "bubu"
    assert [pack["id"] for pack in body["packs"]] == ["bubu"]
    pack = body["packs"][0]
    assert (pack["name"], pack["active"]) == ("Bubu", True)
    assert set(pack["assets"]) == {*MOODS, "peduli", "waspada", "santai", "hero", "avatar"}
    assert pack["assets"]["sedih"] == "/api/mascots/bubu/assets/bubu-lapar.webp"
    assert sorted(pack["declared"]) == sorted(pack["assets"])

    for url in set(pack["assets"].values()):
        picture = client.get(url)
        assert picture.status_code == 200, url
        assert picture.headers["content-type"] == "image/webp"
        assert picture.headers["x-content-type-options"] == "nosniff"
        assert picture.content[:4] == b"RIFF"


def test_mood_points_at_the_pictures_of_the_active_pack(client: TestClient) -> None:
    pin_today(client)
    mood = client.get("/api/mood").json()
    assert mood["mascot"] == {
        "pack": "bubu",
        "name": "Bubu",
        "asset_url": "/api/mascots/bubu/assets/bubu-senang.webp",
        "mood_asset_url": "/api/mascots/bubu/assets/bubu-senang.webp",
        "avatar_url": "/api/mascots/bubu/assets/bubu-avatar.webp",
    }
    # An emergency: the caring picture, while the mood stays senang.
    income(client, 1_000_000, "2026-11-02")
    expense(client, 50_000, "2026-11-03", is_emergency=True)
    caring = client.get("/api/mood").json()
    assert caring["mascot"]["asset_url"].endswith("/bubu-peduli.webp")
    assert caring["mascot"]["mood_asset_url"].endswith("/bubu-senang.webp")
    assert client.get(caring["mascot"]["asset_url"]).status_code == 200


# --- asset endpoint: only declared image files -------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/api/mascots/bubu/assets/manifest.json",
        "/api/mascots/bubu/assets/..%2Fbubu%2Fbubu-senang.webp",
        "/api/mascots/bubu/assets/%2e%2e%2f%2e%2e%2fpyproject.toml",
        "/api/mascots/bubu/assets/..%5C..%5Cpyproject.toml",
        "/api/mascots/bubu/assets/../../../pyproject.toml",
        "/api/mascots/bubu/assets/tidak-ada.webp",
        "/api/mascots/bubu/assets/",
        "/api/mascots/..%2Fbubu/assets/bubu-senang.webp",
        "/api/mascots/%2e%2e/assets/bubu-senang.webp",
        "/api/mascots/BUBU/assets/bubu-senang.webp",
        "/api/mascots/tidak-ada/assets/bubu-senang.webp",
    ],
)
def test_asset_endpoint_serves_nothing_outside_the_manifest(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404, path
    assert response.headers["content-type"].startswith("application/json")
    assert b"bububook" not in response.content.lower()


def test_a_file_in_the_folder_that_the_manifest_does_not_name_is_not_served(
    pack_client: TestClient, packs_dir: Path
) -> None:
    root = _pack(packs_dir, "bubu")
    (root / "rahasia.svg").write_text(SVG, encoding="utf-8")
    (root / "catatan.txt").write_text("bukan gambar", encoding="utf-8")
    assert pack_client.get("/api/mascots/bubu/assets/senang.svg").status_code == 200
    for name in ("rahasia.svg", "catatan.txt", "manifest.json"):
        assert pack_client.get(f"/api/mascots/bubu/assets/{name}").status_code == 404, name


def test_asset_path_refuses_traversal_directly(packs_dir: Path) -> None:
    _pack(packs_dir, "bubu")
    (packs_dir / "luar.svg").write_text(SVG, encoding="utf-8")
    assert mascots.asset_path(packs_dir, "bubu", "senang.svg") is not None
    for pack_id, name in (
        ("bubu", "../luar.svg"),
        ("bubu", "..\\luar.svg"),
        ("bubu", str(packs_dir / "luar.svg")),
        ("bubu", ""),
        ("..", "luar.svg"),
        ("bubu/..", "luar.svg"),
        (".", "luar.svg"),
    ):
        assert mascots.asset_path(packs_dir, pack_id, name) is None, (pack_id, name)


# --- community packs ----------------------------------------------------------------------


def test_a_pack_with_only_three_svg_moods_loads_and_falls_back(packs_dir: Path) -> None:
    _pack(packs_dir, "oren", name="Si Oren", versi_baru={"apa": "saja"})
    pack = mascots.load_pack(packs_dir, "oren")
    assert pack is not None
    assert (pack.name, pack.author) == ("Si Oren", "Komunitas")
    assert set(pack.assets) == set(MOODS)
    assert pack.messages == {}
    resolved = pack.resolved_assets()
    assert resolved["peduli"] == resolved["hero"] == resolved["avatar"] == "senang.svg"
    assert resolved["santai"] == "senang.svg"
    assert resolved["waspada"] == "sedih.svg"
    # A missing extra uses the picture of the current mood when one is given.
    assert pack.file_for("peduli", fallback="marah") == "marah.svg"


def test_png_and_extra_assets_and_messages_are_accepted(packs_dir: Path) -> None:
    _pack(
        packs_dir,
        "kelinci",
        assets={
            "senang": "a.png",
            "sedih": "b.PNG",
            "marah": "c.jpg",
            "peduli": "d.svg",
            "tidur": "e.gif",
        },
        messages={"senang": "Hai dari {nama}!", "marah": ["Hmph.", "", 7], "Tidak Sah": ["x"]},
    )
    pack = mascots.load_pack(packs_dir, "kelinci")
    assert pack is not None
    assert pack.assets["tidur"] == "e.gif"
    assert pack.file_for("peduli") == "d.svg"
    assert pack.messages == {"senang": ["Hai dari {nama}!"], "marah": ["Hmph."]}
    found = mascots.asset_path(packs_dir, "kelinci", "b.PNG")
    assert found is not None
    assert found[1] == "image/png"


@pytest.mark.parametrize(
    "assets",
    [
        {"senang": "senang.svg", "sedih": "sedih.svg"},  # a mood is missing
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": "../luar.svg"},
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": "sub/marah.svg"},
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": "marah.js"},
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": "manifest.json"},
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": "tidak-ada.svg"},
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": 3},
        {"senang": "senang.svg", "sedih": "sedih.svg", "marah": ".tersembunyi.svg"},
    ],
)
def test_a_pack_without_three_safe_mood_files_is_skipped(
    packs_dir: Path, assets: dict[str, Any]
) -> None:
    (packs_dir / "luar.svg").write_text(SVG, encoding="utf-8")
    files = {"senang.svg": SVG, "sedih.svg": SVG, "marah.js": "alert(1)", ".tersembunyi.svg": SVG}
    _pack(packs_dir, "rusak", assets=assets, files=files)
    assert mascots.load_pack(packs_dir, "rusak") is None
    assert mascots.list_packs(packs_dir) == []


def test_unreadable_manifests_and_odd_folders_are_skipped(packs_dir: Path) -> None:
    _pack(packs_dir, "baik")
    (packs_dir / "kosong").mkdir()
    bad_json = packs_dir / "bukan-json"
    bad_json.mkdir()
    (bad_json / mascots.MANIFEST_NAME).write_text("{ini bukan json", encoding="utf-8")
    a_list = packs_dir / "daftar"
    a_list.mkdir()
    (a_list / mascots.MANIFEST_NAME).write_text("[1, 2]", encoding="utf-8")
    big = _pack(packs_dir, "besar")
    (big / mascots.MANIFEST_NAME).write_text(
        json.dumps({"assets": {}, "isi": "x" * (mascots.MAX_MANIFEST_BYTES + 1)}),
        encoding="utf-8",
    )
    _pack(packs_dir, "Huruf Besar")
    (packs_dir / "berkas.txt").write_text("bukan folder", encoding="utf-8")
    assert [pack.id for pack in mascots.list_packs(packs_dir)] == ["baik"]
    assert mascots.list_packs(packs_dir / "tidak-ada") == []


def test_an_optional_asset_that_is_unsafe_is_dropped_not_the_pack(packs_dir: Path) -> None:
    assets = {mood: f"{mood}.svg" for mood in MOODS} | {"hero": "../luar.svg", "avatar": "a.exe"}
    _pack(packs_dir, "oren", assets=assets, files={f"{mood}.svg": SVG for mood in MOODS})
    pack = mascots.load_pack(packs_dir, "oren")
    assert pack is not None
    assert set(pack.assets) == set(MOODS)


def test_choosing_a_community_pack_changes_pictures_name_and_lines(
    pack_client: TestClient, packs_dir: Path
) -> None:
    _pack(packs_dir, "bubu")
    _pack(packs_dir, "oren", name="Si Oren", messages={"senang": ["Halo, ini {nama}!"]})
    listed = pack_client.get("/api/mascots").json()
    assert listed["active"] == "bubu"
    assert [pack["id"] for pack in listed["packs"]] == ["bubu", "oren"]

    # Only an installed pack can be chosen.
    refused = pack_client.put("/api/settings", json={"mascot_pack": "kucing-hilang"})
    assert refused.status_code == 422
    assert "maskot" in refused.json()["detail"]
    chosen = pack_client.put("/api/settings", json={"mascot_pack": "oren"})
    assert chosen.status_code == 200, chosen.text
    assert pack_client.get("/api/mascots").json()["active"] == "oren"

    mood = pack_client.get("/api/mood").json()
    assert mood["mascot"] == {
        "pack": "oren",
        "name": "Si Oren",
        "asset_url": "/api/mascots/oren/assets/senang.svg",
        "mood_asset_url": "/api/mascots/oren/assets/senang.svg",
        "avatar_url": "/api/mascots/oren/assets/senang.svg",
    }
    # Nothing recorded yet: the welcome, in the name of the chosen pack (it has no
    # `baru` line of its own). After the first record the pack's own line is used.
    assert mood["message"].startswith(("Halo, aku Si Oren!", "Selamat datang! Si Oren"))
    assert all("Bubu" not in reason["text"] for reason in mood["reasons"])
    expense(pack_client, 10_000, "2026-11-19")
    mood = pack_client.get("/api/mood").json()
    assert mood["message"] == "Halo, ini Si Oren!"
    assert all("Bubu" not in reason["text"] for reason in mood["reasons"])

    picture = pack_client.get(mood["mascot"]["asset_url"])
    assert picture.status_code == 200
    assert picture.headers["content-type"].startswith("image/svg+xml")
    # A community SVG is a picture only: scripts inside it cannot run.
    policy = picture.headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "sandbox" in policy


def test_a_pack_that_disappears_falls_back_to_bubu(
    pack_client: TestClient, packs_dir: Path
) -> None:
    _pack(packs_dir, "bubu")
    oren = _pack(packs_dir, "oren")
    assert pack_client.put("/api/settings", json={"mascot_pack": "oren"}).status_code == 200
    (oren / mascots.MANIFEST_NAME).unlink()
    assert pack_client.get("/api/mascots").json()["active"] == "bubu"
    assert pack_client.get("/api/mood").json()["mascot"]["pack"] == "bubu"


def test_the_app_still_answers_with_no_pack_at_all(pack_client: TestClient) -> None:
    assert pack_client.get("/api/mascots").json() == {"active": None, "packs": []}
    mood = pack_client.get("/api/mood").json()
    assert mood["mascot"] is None
    assert mood["mood"] == "senang"
    assert mood["message"]
    assert pack_client.get("/api/dashboard").status_code == 200


DEEP_MANIFESTS = {
    # 200 KB, under the size limit: `json.loads` gives up with RecursionError.
    "brackets": "[" * 200_000,
    "nested-assets": '{"name": "Dalam", "assets": ' + '{"senang": ' * 20_000 + "1" + "}" * 20_001,
    "nested-messages": (
        '{"assets": {"senang": "senang.svg", "sedih": "sedih.svg", "marah": "marah.svg"}, '
        '"messages": {"senang": ' + "[" * 100_000 + "]" * 100_000 + "}}"
    ),
}


def _break_manifest(pack: Path, content: str) -> None:
    assert len(content) < mascots.MAX_MANIFEST_BYTES
    (pack / mascots.MANIFEST_NAME).write_text(content, encoding="utf-8")


@pytest.mark.parametrize("kind", sorted(DEEP_MANIFESTS))
def test_a_deeply_nested_manifest_is_skipped_not_a_crash(packs_dir: Path, kind: str) -> None:
    _pack(packs_dir, "baik")
    _break_manifest(_pack(packs_dir, "dalam"), DEEP_MANIFESTS[kind])
    assert mascots.load_pack(packs_dir, "dalam") is None
    assert mascots.asset_path(packs_dir, "dalam", "senang.svg") is None
    assert [pack.id for pack in mascots.list_packs(packs_dir)] == ["baik"]
    assert mascots.active_pack(packs_dir, "dalam") is None


def test_a_path_that_cannot_be_resolved_skips_the_pack(
    packs_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _pack(packs_dir, "oren")

    def broken(self: Path, strict: bool = False) -> Path:
        raise OSError("disk says no")

    monkeypatch.setattr(Path, "resolve", broken)
    assert mascots.load_pack(packs_dir, "oren") is None
    assert mascots.list_packs(packs_dir) == []


@pytest.mark.parametrize("kind", sorted(DEEP_MANIFESTS))
def test_the_app_keeps_answering_when_the_chosen_pack_turns_malicious(
    pack_client: TestClient, packs_dir: Path, kind: str
) -> None:
    _pack(packs_dir, "bubu")
    oren = _pack(packs_dir, "oren")
    assert pack_client.put("/api/settings", json={"mascot_pack": "oren"}).status_code == 200
    _break_manifest(oren, DEEP_MANIFESTS[kind])

    listed = pack_client.get("/api/mascots")
    assert listed.status_code == 200, listed.text
    assert listed.json()["active"] == "bubu"
    assert [pack["id"] for pack in listed.json()["packs"]] == ["bubu"]
    mood = pack_client.get("/api/mood")
    assert mood.status_code == 200, mood.text
    assert mood.json()["mascot"]["pack"] == "bubu"
    assert pack_client.get("/api/dashboard").status_code == 200
    assert pack_client.get("/api/mascots/oren/assets/senang.svg").status_code == 404
    # A broken pack cannot be chosen, and asking for it is a clean refusal.
    assert pack_client.put("/api/settings", json={"mascot_pack": "oren"}).status_code == 422


def test_the_app_keeps_answering_when_the_default_pack_turns_malicious(
    pack_client: TestClient, packs_dir: Path
) -> None:
    _break_manifest(_pack(packs_dir, "bubu"), DEEP_MANIFESTS["brackets"])
    assert pack_client.get("/api/mascots").json() == {"active": None, "packs": []}
    mood = pack_client.get("/api/mood")
    assert mood.status_code == 200, mood.text
    assert mood.json()["mascot"] is None
    assert pack_client.get("/api/dashboard").status_code == 200
