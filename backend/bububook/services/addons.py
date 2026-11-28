"""The Add-on catalog: optional extras gathered on one page.

The catalog is `content/addons.json`, which the project owner edits. The seven keys
are fixed here; the file decides which of them are listed and gives each one a `url`,
a `partner` name, and a `note`. Titles and descriptions are not read from the file:
they are the app's own words (`frontend/src/i18n/id.ts`), so the file cannot be used to
put a description under somebody else's name.

Status of an entry:

- `available`: a feature of this app (it carries the internal `route`); its `url` is
  ignored.
- `link`: the owner filled in a web address the browser can open.
- `soon`: nothing is configured.

Nothing here contacts anybody: the user's own browser opens a link. There is no
payment, no account, and no cloud service behind any entry.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

ADDONS_FILE = "addons.json"
MAX_TEXT = 200
MAX_URL = 500

Status = Literal["available", "link", "soon"]


@dataclass(frozen=True, slots=True)
class AddonKind:
    key: str
    group: str
    # The page of this app that is the feature, when the feature exists.
    route: str | None = None


# The catalog, in the order the page shows it.
KINDS: tuple[AddonKind, ...] = (
    AddonKind("karakter", "karakter", route="/karakter"),
    AddonKind("toko_karakter", "karakter"),
    AddonKind("cloud", "data"),
    AddonKind("tabungan", "produk"),
    AddonKind("deposito", "produk"),
    AddonKind("asuransi", "produk"),
    AddonKind("konsultasi", "konsultasi"),
)
KIND_BY_KEY = {kind.key: kind for kind in KINDS}


@dataclass(frozen=True, slots=True)
class Addon:
    key: str
    group: str
    status: Status
    route: str | None
    url: str
    partner: str
    note: str


def _usable_url(value: object) -> str | None:
    """A web address the browser can open, or None."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if not url or len(url) > MAX_URL:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return url


def _text(value: object) -> str:
    return " ".join(value.split())[:MAX_TEXT] if isinstance(value, str) else ""


def load_addons(content_dir: Path) -> list[Addon]:
    """The entries to show. A missing or broken file gives an empty list."""
    path = content_dir / ADDONS_FILE
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("addons: catalog file is missing or not valid JSON")
        return []
    if not isinstance(entries, list):
        return []
    found: dict[str, Addon] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key = entry.get("key")
        kind = KIND_BY_KEY.get(key) if isinstance(key, str) else None
        if kind is None or kind.key in found:
            continue  # unknown key, or a second entry for the same key
        url = None if kind.route else _usable_url(entry.get("url"))
        status: Status = "available" if kind.route else "link" if url else "soon"
        found[kind.key] = Addon(
            key=kind.key,
            group=kind.group,
            status=status,
            route=kind.route,
            url=url or "",
            # A partner is named only next to a link that leads to it.
            partner=_text(entry.get("partner")) if url else "",
            note=_text(entry.get("note")),
        )
    return [found[kind.key] for kind in KINDS if kind.key in found]
