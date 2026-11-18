"""Parser contract shared by the generic importers and the source-specific plugins.

Never invent a statement format: a plugin in `parsers/plugins/` may only be written
from a real sample file in `samples/`.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RawTransaction:
    """One row read from a statement, before deduplication and categorization.

    `amount` is signed integer rupiah: negative is money out, positive is money in.
    """

    date: date
    amount: int
    description: str
    merchant: str | None = None


@runtime_checkable
class StatementParser(Protocol):
    """A source-specific parser. `head_text` is the first part of the file as text."""

    source_type: str

    def can_parse(self, path: Path, head_text: str) -> bool: ...

    def parse(self, path: Path) -> list[RawTransaction]: ...


class ParseError(Exception):
    """The file cannot be read. `message` is shown to the user (Bahasa Indonesia).

    The message must never contain raw statement contents.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
