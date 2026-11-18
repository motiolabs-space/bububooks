"""What may leave the machine, and in which shape (PRD 8, build spec 2.3).

Only a transaction's date, amount, and description go to an AI provider, and every
account or card number inside a description is masked down to its last 4 digits first.
"""

import re
from collections.abc import Callable

# Eight digits or more, written in a row or in groups (`1234 5678`, `123-456-7890`,
# `0812.3456.7890`). A description has no amount column to protect, so this is greedy
# on purpose: masking a date or an amount that is repeated in the text costs nothing.
_NUMBER_IN_DESCRIPTION = re.compile(r"\d(?:[ .\-/]?\d){7,}")

# In a statement line the date and the amounts must stay readable, so only these go:
# a card number in groups of four, eight digits or more in a row, and a number written in
# groups with "." or "-" that has ten digits or more and is not a thousands-grouped amount.
_NUMBER_IN_LINE = re.compile(
    r"\b\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{4}\b"
    r"|(?<![\d.,-])\d+(?:[.-]\d+)+(?![\d])"
    r"|\d{8,}"
)
_GROUPED_AMOUNT = re.compile(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?")
_DIGIT_GROUPS = re.compile(r"\d+(?:[.-]\d+)+")

MAX_DESCRIPTION_CHARS = 200


def mask_keep_last4(value: str) -> str:
    """Replace every digit but the last four with `*`. Other characters stay."""
    to_hide = sum(char.isdigit() for char in value) - 4
    masked: list[str] = []
    for char in value:
        if char.isdigit() and to_hide > 0:
            masked.append("*")
            to_hide -= 1
        else:
            masked.append(char)
    return "".join(masked)


def _replace_numbers(text: str, replace: Callable[[str], str]) -> str:
    def swap(match: re.Match[str]) -> str:
        value = match.group(0)
        if _DIGIT_GROUPS.fullmatch(value) and (
            sum(char.isdigit() for char in value) < 10 or _GROUPED_AMOUNT.fullmatch(value)
        ):
            return value  # a date, a short code, or an amount such as 1.250.000.000
        return replace(value)

    return _NUMBER_IN_LINE.sub(swap, text)


def mask_statement_line(text: str) -> str:
    """Hide account and card numbers in a statement line, keeping dates and amounts."""
    return _replace_numbers(text, mask_keep_last4)


def blank_statement_numbers(text: str) -> str:
    """The same line with those numbers turned into spaces, so nothing reads them as amounts."""
    return _replace_numbers(text, lambda value: " " * len(value))


def mask_description(description: str) -> str:
    """A description that is safe to send: one line, numbers masked, bounded length."""
    text = " ".join(description.split())
    text = _NUMBER_IN_DESCRIPTION.sub(lambda match: mask_keep_last4(match.group(0)), text)
    return text[:MAX_DESCRIPTION_CHARS]
