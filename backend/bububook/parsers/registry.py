"""Finds the parser for a file: plugin match first, then generic CSV/XLSX, then PDF text."""

import importlib
import logging
import pkgutil
from pathlib import Path
from typing import Literal

from bububook.parsers import plugins as plugins_package
from bububook.parsers.base import ParseError, StatementParser
from bububook.parsers.generic_csv import CSV_SUFFIXES, XLSX_SUFFIXES, decode_text, read_xlsx_grid
from bububook.parsers.pdf_text import PDF_SUFFIXES, extract_pdf_text
from bububook.parsers.values import cell_text

logger = logging.getLogger(__name__)

FileKind = Literal["csv", "xlsx", "pdf"]
HEAD_BYTES = 4096
HEAD_ROWS = 20


def load_plugins() -> list[StatementParser]:
    """Every parser listed in a `PARSERS` variable of a module in `parsers/plugins/`."""
    found: list[StatementParser] = []
    for module_info in pkgutil.iter_modules(plugins_package.__path__):
        module = importlib.import_module(f"{plugins_package.__name__}.{module_info.name}")
        for parser in getattr(module, "PARSERS", []):
            if isinstance(parser, StatementParser):
                found.append(parser)
            else:
                logger.warning("Plugin %s lists something that is not a parser", module_info.name)
    return found


def file_kind(path: Path) -> FileKind | None:
    suffix = path.suffix.lower()
    if suffix in CSV_SUFFIXES:
        return "csv"
    if suffix in XLSX_SUFFIXES:
        return "xlsx"
    if suffix in PDF_SUFFIXES:
        return "pdf"
    return None


def read_head_text(path: Path) -> str:
    """The start of the file as text, for `StatementParser.can_parse`. "" when unreadable."""
    kind = file_kind(path)
    try:
        if kind == "csv":
            with path.open("rb") as handle:
                return decode_text(handle.read(HEAD_BYTES))
        if kind == "xlsx":
            rows = read_xlsx_grid(path)[:HEAD_ROWS]
            return "\n".join(" | ".join(cell_text(cell) for cell in row) for row in rows)
        if kind == "pdf":
            return extract_pdf_text(path, max_pages=1)[:HEAD_BYTES]
    except (OSError, ParseError):
        return ""
    return ""


def find_plugin(
    path: Path, head_text: str, plugins: list[StatementParser]
) -> StatementParser | None:
    for parser in plugins:
        try:
            if parser.can_parse(path, head_text):
                return parser
        except Exception as exc:
            # A broken plugin must not stop the generic importers. Never log the contents.
            logger.warning(
                "Plugin %s failed in can_parse (%s)", parser.source_type, type(exc).__name__
            )
    return None
