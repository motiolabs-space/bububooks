"""Mascot packs and the mood engine: LOW findings of the Phase 5 review (P5-L1, L2, L5)."""

import json
import logging
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry

from bububook.models import MoodSnapshot, Setting
from bububook.services import mascots
from bububook.services.mood import KEY_STARTED_ON
from tests.ledger_fixtures import expense, income, pin_today

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle r="3"/></svg>'
MOODS = ("senang", "sedih", "marah")


def _pack(folder: Path, pack_id: str, *, bom: bool = False, name: str = "Paket") -> Path:
    root = folder / pack_id
    root.mkdir(parents=True)
    for mood in MOODS:
        (root / f"{mood}.svg").write_text(SVG, encoding="utf-8")
    data = {"name": name, "assets": {mood: f"{mood}.svg" for mood in MOODS}}
    (root / mascots.MANIFEST_NAME).write_text(
        json.dumps(data), encoding="utf-8-sig" if bom else "utf-8"
    )
    return root


def _touch(path: Path, seconds: int) -> None:
    """Move the modification time on, as an edit does (some disks keep whole seconds)."""
    stat = path.stat()
    os.utime(path, (stat.st_atime + seconds, stat.st_mtime + seconds))


# --- P5-L1 ---------------------------------------------------------------------------------


def test_a_manifest_saved_as_utf8_with_bom_is_read(tmp_path: Path) -> None:
    root = _pack(tmp_path, "jendela", bom=True, name="Kucing Jendela")
    assert (root / mascots.MANIFEST_NAME).read_bytes().startswith(b"\xef\xbb\xbf")
    pack = mascots.load_pack(tmp_path, "jendela")
    assert pack is not None
    assert pack.name == "Kucing Jendela"
    assert [item.id for item in mascots.list_packs(tmp_path)] == ["jendela"]


# --- P5-L2 ---------------------------------------------------------------------------------


def test_the_manifest_is_parsed_once_until_it_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _pack(tmp_path, "hemat", name="Pertama")
    manifest = root / mascots.MANIFEST_NAME
    parsed: list[int] = []
    real_loads = json.loads

    def counting_loads(text: str) -> object:
        parsed.append(1)
        return real_loads(text)

    monkeypatch.setattr(json, "loads", counting_loads)
    for _ in range(5):
        pack = mascots.load_pack(tmp_path, "hemat")
        assert pack is not None and pack.name == "Pertama"
        assert mascots.asset_path(tmp_path, "hemat", "senang.svg") is not None
    assert len(parsed) == 1

    # An edit is seen at the next call.
    data = real_loads(manifest.read_text(encoding="utf-8"))
    manifest.write_text(json.dumps({**data, "name": "Kedua yang baru"}), encoding="utf-8")
    _touch(manifest, 5)
    changed = mascots.load_pack(tmp_path, "hemat")
    assert changed is not None and changed.name == "Kedua yang baru"
    assert len(parsed) == 2


def test_the_files_a_manifest_names_are_checked_on_every_call(tmp_path: Path) -> None:
    """Only the parsed text is remembered: what may be served is decided each time."""
    root = _pack(tmp_path, "awas")
    assert mascots.asset_path(tmp_path, "awas", "marah.svg") is not None
    (root / "marah.svg").unlink()
    assert mascots.load_pack(tmp_path, "awas") is None
    assert mascots.asset_path(tmp_path, "awas", "marah.svg") is None
    (root / "marah.svg").write_text(SVG, encoding="utf-8")
    assert mascots.load_pack(tmp_path, "awas") is not None


def test_a_broken_pack_is_reported_once_per_change(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    broken = tmp_path / "rusak"
    broken.mkdir()
    manifest = broken / mascots.MANIFEST_NAME
    manifest.write_text("{ini bukan json", encoding="utf-8")
    incomplete = _pack(tmp_path, "kurang")
    (incomplete / "marah.svg").unlink()

    def warnings() -> list[str]:
        return [record.getMessage() for record in caplog.records if record.name == mascots.__name__]

    with caplog.at_level(logging.WARNING, logger=mascots.__name__):
        for _ in range(4):
            assert mascots.list_packs(tmp_path) == []
        assert warnings() == [
            "mascot pack kurang: mood assets missing: marah",
            "mascot pack rusak: manifest cannot be read",
        ]

        # Another problem in the same pack is news; the same one again is not.
        manifest.write_text('{"name": "tanpa gambar"}', encoding="utf-8")
        _touch(manifest, 5)
        for _ in range(3):
            mascots.list_packs(tmp_path)
        assert warnings()[2:] == ["mascot pack rusak: manifest has no assets"]

        # A pack that was repaired and breaks again is reported again.
        (incomplete / "marah.svg").write_text(SVG, encoding="utf-8")
        assert [pack.id for pack in mascots.list_packs(tmp_path)] == ["kurang"]
        (incomplete / "marah.svg").unlink()
        mascots.list_packs(tmp_path)
        assert warnings()[3:] == ["mascot pack kurang: mood assets missing: marah"]


# --- P5-L5 ---------------------------------------------------------------------------------


def _make_read_only(client: TestClient) -> None:
    """Every new connection refuses writes, as a database in a read-only folder does."""
    engine = client.app.state.engine  # type: ignore[attr-defined]

    def query_only(connection: DBAPIConnection, record: ConnectionPoolEntry) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA query_only=ON")
        cursor.close()

    event.listen(engine, "connect", query_only)
    engine.dispose()


def _rows(client: TestClient) -> tuple[int, int]:
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        snapshots = session.scalar(select(func.count()).select_from(MoodSnapshot)) or 0
        started = session.scalar(
            select(func.count()).select_from(Setting).where(Setting.key == KEY_STARTED_ON)
        )
        return snapshots, started or 0


def test_the_mood_and_the_dashboard_answer_on_a_database_that_cannot_be_written(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    pin_today(client)
    income(client, 10_000_000, "2026-11-01")
    expense(client, 250_000, "2026-11-02")
    assert _rows(client) == (0, 0)
    _make_read_only(client)

    with caplog.at_level(logging.WARNING, logger="bububook.services.mood"):
        mood = client.get("/api/mood")
        dashboard = client.get("/api/dashboard", params={"month": "2026-11"})
    assert mood.status_code == 200, mood.text
    assert dashboard.status_code == 200, dashboard.text
    assert mood.json()["mood"] in {"senang", "sedih", "marah"}
    assert dashboard.json()["mood"]["mood"] == mood.json()["mood"]
    assert dashboard.json()["totals"]["pemasukan"] == 10_000_000
    # Nothing was stored, and the log says so without any of the user's data.
    assert _rows(client) == (0, 0)
    messages = [record.getMessage() for record in caplog.records]
    assert messages and all(text.startswith("mood: snapshot not saved (") for text in messages)
    # The other read pages keep working too.
    for path in ("/api/transactions", "/api/funds/summary?month=2026-11", "/api/mascots"):
        assert client.get(path).status_code == 200, path


def test_the_snapshot_is_still_written_on_a_normal_database(client: TestClient) -> None:
    pin_today(client)
    assert client.get("/api/mood").status_code == 200
    assert _rows(client) == (1, 1)
    assert client.get("/api/dashboard").status_code == 200
    assert _rows(client) == (1, 1)
