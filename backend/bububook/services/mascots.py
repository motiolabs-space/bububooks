"""Mascot packs, also called character packs (build spec 7.5, PRD F6 rule 6).

A pack is a folder `mascots/<id>/` with a `manifest.json`:

    {
      "name": "Bubu",
      "author": "...",
      "transparent": true,
      "assets": {"senang": "senang.webp", "sedih": "sedih.webp", "marah": "marah.webp"},
      "animations": {"senang": "senang.webm", "makan": "makan.webm"},
      "messages": {"senang": ["..."], "marah": "..."}
    }

Only `name` and the three mood pictures are required. Unknown manifest fields are
ignored, so a newer pack still loads in an older app. `messages` may hold lines per
mood or expression, and `baru` for a book without any record yet (the app has its own
welcome when a pack brings none). `transparent` says that the art has a transparent
background, so the app must not blend it into the card (default false).

Slots. Every place the character appears is a named slot, listed in `SLOTS` (the one
catalog; the API returns it). A slot has a `fallback`, another slot that stands in when
the pack brings nothing for it, and the fallbacks chain: `impor` -> `waspada` -> `sedih`.
The three moods have no fallback, which is why their pictures are required. `animated`
says whether the app shows an animation in that place: only `avatar` (a 38px mark) does
not, and an animation declared for it is ignored.

`assets` holds the picture of a slot and `animations` a short silent clip for it
(`.webm` or `.mp4`). What a slot shows:

1. Walk the chain from the slot. The first key that the pack declares a picture or an
   animation for wins.
2. The animation is the winner's own, if it has one. It is never taken from a key
   further along the chain.
3. The picture is the winner's own, or, when the winner has only an animation, the
   nearest picture further along the chain. It is the poster of the clip and what is
   shown when the user asks for reduced motion.

So a slot never shows an animation that belongs to a later key than its picture: a
`senang` clip does not play behind a `catat` picture.

Asset files are plain file names inside the pack folder, of an image type (`assets`)
or a video type (`animations`). Only files that a manifest declares are ever served.
An animation above `MAX_ANIMATION_BYTES` is ignored and reported once in the log.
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

IMAGE_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
}
VIDEO_TYPES = {
    ".webm": "video/webm",
    ".mp4": "video/mp4",
}
MEDIA_TYPES = IMAGE_TYPES | VIDEO_TYPES
# A looping clip of a few seconds is one or two megabytes. Anything far above that is
# a mistake (a raw export), and every page that shows the slot would download it.
MAX_ANIMATION_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Slot:
    """One place where the character appears."""

    key: str
    # The slot that stands in when the pack brings nothing for this one.
    fallback: str | None
    # Whether the app plays an animation in this place.
    animated: bool = True


_SENANG = Mood.SENANG.value
_SEDIH = Mood.SEDIH.value

# The catalog, in the order the app lists it. The three moods come first.
SLOTS: tuple[Slot, ...] = (
    Slot(_SENANG, None),
    Slot(_SEDIH, None),
    Slot(Mood.MARAH.value, None),
    Slot("peduli", _SENANG),  # supportive message for Darurat transactions
    Slot("waspada", _SEDIH),  # an overspent Pos Dana
    Slot("santai", _SENANG),
    Slot("hero", _SENANG),  # onboarding
    Slot("avatar", _SENANG, animated=False),  # brand mark, 38px
    Slot("makan", _SENANG),  # mood card right after a record or "Beri makan"
    Slot("catat", _SENANG),  # Catat Transaksi
    Slot("rencana", _SENANG),  # Rencana Keuangan and the plan form
    Slot("impor", "waspada"),  # Impor drop zone
    Slot("tips", "santai"),  # Tips Keuangan
    Slot("kosong", "santai"),  # empty lists
    Slot("galat", "santai"),  # 404 and load errors
    Slot("tidur", "santai"),  # sidebar footer
)
SLOT_BY_KEY = {slot.key: slot for slot in SLOTS}

REQUIRED_ASSETS = tuple(slot.key for slot in SLOTS if slot.fallback is None)
# Optional asset -> the slot that stands in when the pack does not have it.
OPTIONAL_ASSETS = {slot.key: slot.fallback for slot in SLOTS if slot.fallback is not None}


def slot_chain(key: str, fallback: str | None = None) -> list[str]:
    """The key and the slots that stand in for it, nearest first.

    `fallback` replaces the catalog's own first fallback (the mood card passes the
    current mood). A key outside the catalog falls back to `senang`.
    """
    chain = [key]
    following = fallback
    if following is None:
        following = _next_key(key)
    while following is not None and following not in chain:
        chain.append(following)
        following = _next_key(following)
    return chain


def _next_key(key: str) -> str | None:
    slot = SLOT_BY_KEY.get(key)
    return slot.fallback if slot is not None else _SENANG


@dataclass(frozen=True, slots=True)
class ResolvedSlot:
    """What a slot shows (the rule is in the module docstring)."""

    # The key whose picture is shown, and the file.
    source: str
    image: str
    # The clip, only when the winning key brings its own.
    animation: str | None


@dataclass(frozen=True, slots=True)
class MascotPack:
    id: str
    name: str
    author: str
    description: str
    version: str
    folder: Path
    # Slot key -> picture file name, only what the manifest declares and what exists.
    assets: dict[str, str]
    messages: dict[str, list[str]] = field(default_factory=dict)
    # Slot key -> clip file name, declared, existing, and not above the size limit.
    animations: dict[str, str] = field(default_factory=dict)
    # The art has a transparent background.
    transparent: bool = False

    def resolve(self, key: str, fallback: str | None = None) -> ResolvedSlot:
        """What the slot shows: its picture, and its animation when it has one."""
        chain = slot_chain(key, fallback)
        animation: str | None = None
        slot = SLOT_BY_KEY.get(key)
        # A place that plays no animation (`avatar`) looks at pictures only.
        clips = self.animations if slot is None or slot.animated else {}
        for index, candidate in enumerate(chain):
            if candidate in self.assets or candidate in clips:
                animation = clips.get(candidate)
                chain = chain[index:]
                break
        for candidate in chain:
            if candidate in self.assets:
                return ResolvedSlot(candidate, self.assets[candidate], animation)
        # Unreachable for a loaded pack: every chain ends in a mood, and a pack
        # without the three mood pictures does not load.
        return ResolvedSlot(_SENANG, self.assets[_SENANG], animation)

    def file_for(self, key: str, fallback: str | None = None) -> str:
        """The picture file for a slot; a missing one uses its fallback."""
        return self.resolve(key, fallback).image

    def keys(self) -> list[str]:
        """Every slot of the catalog, then whatever else the pack declares."""
        return list(dict.fromkeys([*SLOT_BY_KEY, *self.assets, *self.animations]))

    def resolved_assets(self) -> dict[str, str]:
        """Every known key with a picture file, fallbacks applied."""
        return {key: self.file_for(key) for key in self.keys()}

    def resolved_animations(self) -> dict[str, str]:
        """The keys that show an animation, fallbacks applied."""
        resolved = {key: self.resolve(key).animation for key in self.keys()}
        return {key: file_name for key, file_name in resolved.items() if file_name is not None}


def _asset_file(folder: Path, value: Any, types: dict[str, str]) -> str | None:
    """A declared asset file name when it is safe to serve, else None."""
    if not isinstance(value, str) or not ASSET_FILE.fullmatch(value):
        return None
    if Path(value).suffix.lower() not in types:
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


# A manifest as it was last read: (modification time, size) and what it held, or
# `_UNREADABLE`. Every mood read, dashboard read, and picture request asks for the
# pack, and the manifest changes only when someone edits it. The files a manifest
# names are still checked on every call: whether a file may be served is never cached.
_Signature = tuple[int, int]
_UNREADABLE: Any = object()
_MANIFESTS: dict[Path, tuple[_Signature, Any]] = {}
# What was last written to the log about a pack, so that a broken pack in the folder
# is reported once per change and not on every request.
_REPORTED: dict[Path, tuple[_Signature, str]] = {}
MAX_REMEMBERED_MANIFESTS = 64


def _report(manifest: Path, signature: _Signature, pack_id: str, problem: str) -> None:
    if _REPORTED.get(manifest) == (signature, problem):
        return
    if len(_REPORTED) >= MAX_REMEMBERED_MANIFESTS:
        _REPORTED.clear()
    _REPORTED[manifest] = (signature, problem)
    logger.warning("mascot pack %s: %s", pack_id, problem)


def _manifest_data(manifest: Path, signature: _Signature) -> Any:
    """The parsed manifest, read again only when the file has changed."""
    remembered = _MANIFESTS.get(manifest)
    if remembered is not None and remembered[0] == signature:
        return remembered[1]
    try:
        # `utf-8-sig`: some Windows editors save "UTF-8 with BOM", which is still UTF-8.
        data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError, MemoryError):
        data = _UNREADABLE
    if len(_MANIFESTS) >= MAX_REMEMBERED_MANIFESTS:
        _MANIFESTS.clear()
    _MANIFESTS[manifest] = (signature, data)
    return data


def load_pack(mascots_dir: Path, pack_id: str) -> MascotPack | None:
    """Read one pack. None when the folder or its manifest cannot be used."""
    if not PACK_ID.fullmatch(pack_id):
        return None
    folder = mascots_dir / pack_id
    manifest = folder / MANIFEST_NAME
    signature: _Signature = (0, 0)
    # One guard for reading and checking: a pack is a file from someone else, and
    # nothing in it may take the app down. `json.loads` raises RecursionError on deep
    # nesting, and resolving a path can fail on its own.
    try:
        if not manifest.is_file():
            return None
        stat = manifest.stat()
        if stat.st_size > MAX_MANIFEST_BYTES:
            return None
        signature = (stat.st_mtime_ns, stat.st_size)
        data = _manifest_data(manifest, signature)
        if data is _UNREADABLE:
            _report(manifest, signature, pack_id, "manifest cannot be read")
            return None
        if not isinstance(data, dict) or not isinstance(data.get("assets"), dict):
            _report(manifest, signature, pack_id, "manifest has no assets")
            return None
        assets: dict[str, str] = {}
        for key, value in data["assets"].items():
            if not isinstance(key, str) or not ASSET_KEY.fullmatch(key):
                continue
            file_name = _asset_file(folder, value, IMAGE_TYPES)
            if file_name is not None:
                assets[key] = file_name
        animations: dict[str, str] = {}
        too_large = 0
        declared = data.get("animations")
        for key, value in (declared if isinstance(declared, dict) else {}).items():
            if not isinstance(key, str) or not ASSET_KEY.fullmatch(key):
                continue
            slot = SLOT_BY_KEY.get(key)
            if slot is not None and not slot.animated:
                continue
            file_name = _asset_file(folder, value, VIDEO_TYPES)
            if file_name is None:
                continue
            if (folder / file_name).stat().st_size > MAX_ANIMATION_BYTES:
                too_large += 1
                continue
            animations[key] = file_name
        texts = _messages(data.get("messages"))
    except (OSError, ValueError, RecursionError, MemoryError):
        _report(manifest, signature, pack_id, "manifest cannot be read")
        return None
    missing = [key for key in REQUIRED_ASSETS if key not in assets]
    if missing:
        _report(manifest, signature, pack_id, f"mood assets missing: {', '.join(missing)}")
        return None
    if too_large:
        # The pack still loads: those slots fall back to a picture.
        _report(manifest, signature, pack_id, f"animation files too large, ignored: {too_large}")
    else:
        _REPORTED.pop(manifest, None)
    return MascotPack(
        id=pack_id,
        name=_text(data.get("name"), 60) or pack_id,
        author=_text(data.get("author"), 120),
        description=_text(data.get("description"), 300),
        version=_text(data.get("version"), 40),
        folder=folder,
        assets=assets,
        messages=texts,
        animations=animations,
        transparent=data.get("transparent") is True,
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
    """(file, media type) for a picture or clip that the pack declares, else None.

    The file name is compared with the names in the manifest and never joined into a
    path on its own, so `..`, absolute paths, and undeclared files all end here.
    """
    pack = load_pack(mascots_dir, pack_id)
    if pack is None:
        return None
    if file_name not in pack.assets.values() and file_name not in pack.animations.values():
        return None
    return pack.folder / file_name, MEDIA_TYPES[Path(file_name).suffix.lower()]


def asset_url(pack: MascotPack, file_name: str) -> str:
    return f"/api/mascots/{pack.id}/assets/{file_name.replace(' ', '%20')}"
