"""Tips Keuangan channel shortcuts (PRD F9, build spec 7.6).

The links are read from `content/links.json`, which the project owner fills in. An
entry without a usable URL is hidden. Nothing here contacts any platform: the user's
own browser opens the link.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

PLATFORMS = ("instagram", "tiktok", "youtube")
LINKS_FILE = "links.json"
MAX_TEXT = 200
MAX_URL = 500


@dataclass(frozen=True, slots=True)
class TipLink:
    platform: str
    label: str
    description: str
    url: str


def _usable_url(value: object) -> str | None:
    """A web address the browser can open, or None. An empty URL hides the entry."""
    if not isinstance(value, str):
        return None
    url = value.strip()
    if not url or len(url) > MAX_URL:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.hostname:
        return None
    return url


def _text(value: object) -> str:
    return value.strip()[:MAX_TEXT] if isinstance(value, str) else ""


def load_links(content_dir: Path) -> list[TipLink]:
    """The channel cards to show. A missing or broken file gives an empty list."""
    path = content_dir / LINKS_FILE
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("tips: links file is missing or not valid JSON")
        return []
    if not isinstance(entries, list):
        return []
    links: list[TipLink] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        platform = _text(entry.get("platform")).lower()
        url = _usable_url(entry.get("url"))
        if platform not in PLATFORMS or url is None:
            continue
        links.append(
            TipLink(
                platform=platform,
                label=_text(entry.get("label")),
                description=_text(entry.get("description")),
                url=url,
            )
        )
    return links
