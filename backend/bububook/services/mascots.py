"""Mascot packs (build spec 7.5, PRD F6 rule 6).

A pack is a folder `mascots/<id>/` with a `manifest.json`:

    {
      "name": "Bubu",
      "author": "...",
      "assets": {"senang": "happy.svg", "sedih": "sad.svg", "marah": "angry.svg"},
      "messages": {"senang": ["..."], "marah": "..."}
    }

Only `name` and the three mood assets are required. Optional assets (`peduli`,
`waspada`, `santai`, `hero`, `avatar`) fall back to a mood asset when they are missing.
Unknown manifest fields are ignored, so a newer pack still loads in an older app.
`messages` may hold lines per mood or expression, and `baru` for a book without any
record yet (the app has its own welcome when a pack brings none).

Asset files are plain file names inside the pack folder, of an image type. Only files
that a manifest declares are ever served.
"""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bububook.models.enums import Mood

logger = logging.getLogger(__name__)

MANIFEST_NAME = "manifest.json"
MAX_MANIFEST_BYTES = 256 * 1024
MAX_MESSAGES_PER_KEY = 20
MAX_MESSAGE_LENGTH = 300
DEFAULT_PACK = "bubu"

PACK_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
ASSET_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
# A plain file name: no folder part, no leading dot.
ASSET_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,119}$")

MEDIA_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
}

REQUIRED_ASSETS = tuple(mood.value for mood in Mood)
# Optional asset -> the mood asset shown when the pack does not have it.
OPTIONAL_ASSETS = {
    "peduli": Mood.SENANG.value,  # supportive message for Darurat transactions
    "waspada": Mood.SEDIH.value,  # an overspent Pos Dana
    "santai": Mood.SENANG.value,  # empty states
    "hero": Mood.SENANG.value,
    "avatar": Mood.SENANG.value,
}


@dataclass(frozen=True, slots=True)
class MascotPack:
    id: str
    name: str
    author: str
    description: str
    version: str
    folder: Path
    # Asset key -> file name, only what the manifest declares and what exists.
    assets: dict[str, str]
    messages: dict[str, list[str]] = field(default_factory=dict)

    def file_for(self, key: str, fallback: str | None = None) -> str:
        """The file for an asset key; a missing optional asset uses a mood asset."""
        if key in self.assets:
            return self.assets[key]
        if fallback is not None and fallback in self.assets:
            return self.assets[fallback]
        return self.assets[OPTIONAL_ASSETS.get(key, Mood.SENANG.value)]

    def resolved_assets(self) -> dict[str, str]:
        """Every known asset key with a file, fallbacks applied."""
        keys = [*REQUIRED_ASSETS, *OPTIONAL_ASSETS, *self.assets]
        return {key: self.file_for(key) for key in dict.fromkeys(keys)}


def _asset_file(folder: Path, value: Any) -> str | None:
    """A declared asset file name when it is safe to serve, else None."""
    if not isinstance(value, str) or not ASSET_FILE.fullmatch(value):
        return None
    if Path(value).suffix.lower() not in MEDIA_TYPES:
        return None
    root = folder.resolve()
    candidate = (root / value).resolve()
    # A link that points out of the pack folder is refused.
    if candidate.parent != root or not candidate.is_file():
        return None
    return value


def _messages(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    result: dict[str, list[str]] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not ASSET_KEY.fullmatch(key):
            continue
        lines = [value] if isinstance(value, str) else value
        if not isinstance(lines, list):
            continue
        kept = [
            line.strip()[:MAX_MESSAGE_LENGTH]
            for line in lines
            if isinstance(line, str) and line.strip()
        ][:MAX_MESSAGES_PER_KEY]
        if kept:
            result[key] = kept
    return result


def _text(raw: Any, limit: int) -> str:
    return raw.strip()[:limit] if isinstance(raw, str) else ""


def load_pack(mascots_dir: Path, pack_id: str) -> MascotPack | None:
    """Read one pack. None when the folder or its manifest cannot be used."""
    if not PACK_ID.fullmatch(pack_id):
        return None
    folder = mascots_dir / pack_id
    manifest = folder / MANIFEST_NAME
    # One guard for reading and checking: a pack is a file from someone else, and
    # nothing in it may take the app down. `json.loads` raises RecursionError on deep
    # nesting, and resolving a path can fail on its own.
    try:
        if not manifest.is_file() or manifest.stat().st_size > MAX_MANIFEST_BYTES:
            return None
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("assets"), dict):
            logger.warning("mascot pack %s: manifest has no assets", pack_id)
            return None
        assets: dict[str, str] = {}
        for key, value in data["assets"].items():
            if not isinstance(key, str) or not ASSET_KEY.fullmatch(key):
                continue
            file_name = _asset_file(folder, value)
            if file_name is not None:
                assets[key] = file_name
        texts = _messages(data.get("messages"))
    except (OSError, ValueError, RecursionError, MemoryError):
        logger.warning("mascot pack %s: manifest cannot be read", pack_id)
        return None
    missing = [key for key in REQUIRED_ASSETS if key not in assets]
    if missing:
        logger.warning("mascot pack %s: mood assets missing: %s", pack_id, ", ".join(missing))
        return None
    return MascotPack(
        id=pack_id,
        name=_text(data.get("name"), 60) or pack_id,
        author=_text(data.get("author"), 120),
        description=_text(data.get("description"), 300),
        version=_text(data.get("version"), 40),
        folder=folder,
        assets=assets,
        messages=texts,
    )


def list_packs(mascots_dir: Path) -> list[MascotPack]:
    """Every usable pack, the default pack first, then by id."""
    if not mascots_dir.is_dir():
        return []
    packs: list[MascotPack] = []
    for folder in sorted(mascots_dir.iterdir()):
        if folder.is_dir():
            pack = load_pack(mascots_dir, folder.name)
            if pack is not None:
                packs.append(pack)
    packs.sort(key=lambda pack: (pack.id != DEFAULT_PACK, pack.id))
    return packs


def active_pack(mascots_dir: Path, wanted: str) -> MascotPack | None:
    """The pack from the settings; the default pack when that one is gone or broken."""
    pack = load_pack(mascots_dir, wanted)
    if pack is None and wanted != DEFAULT_PACK:
        pack = load_pack(mascots_dir, DEFAULT_PACK)
    return pack


def asset_path(mascots_dir: Path, pack_id: str, file_name: str) -> tuple[Path, str] | None:
    """(file, media type) for an asset that the pack declares, else None.

    The file name is compared with the names in the manifest and never joined into a
    path on its own, so `..`, absolute paths, and undeclared files all end here.
    """
    pack = load_pack(mascots_dir, pack_id)
    if pack is None or file_name not in pack.assets.values():
        return None
    return pack.folder / file_name, MEDIA_TYPES[Path(file_name).suffix.lower()]


def asset_url(pack: MascotPack, file_name: str) -> str:
    return f"/api/mascots/{pack.id}/assets/{file_name.replace(' ', '%20')}"
