"""Comparing names the way a person reads them, the same on every database."""

import unicodedata


def name_key(name: str) -> str:
    """The form two names are compared in: Unicode-normalized, case-folded, one-spaced.

    `Ébène`, `ÉBÈNE`, and `E` + combining accent + `bène` all give the same key. This is
    done in Python because SQL `lower()` differs between SQLite and PostgreSQL.
    """
    folded = unicodedata.normalize("NFKC", name).casefold()
    return " ".join(unicodedata.normalize("NFKC", folded).split())
