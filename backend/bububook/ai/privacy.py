"""What may leave the machine, and in which shape (PRD 8, build spec 2.3).

Only a transaction's date, amount, and description go to an AI provider, and every
account, card, or phone number is masked down to its last 4 digits first.

One mask is used everywhere: a run of `MIN_MASKED_DIGITS` digits or more, written in a
row or in groups with up to three separator characters between the digits
(`1234 5678`, `123-456-7890`, `0812.3456.7890`, `1234 - 5678`, `1234_5678`).

A description is masked as a whole. In a statement line the dates and the amounts must
stay readable, so those spans, and only those, are set aside first:

- every date;
- a number with thousands groups and a decimal part behind the other mark
  (`1.250.000,00`, `1,250,000.00`), anywhere in the line;
- the numbers that close the line (amount, or debit, credit, and balance), read from
  the right: thousands-grouped numbers, and plain numbers of 4 to 7 digits that do not
  follow another number. A grouped number of ten digits or more without a decimal part
  only counts when it is the very last number of the line. Words may stand behind a
  grouped number of up to seven digits (`25.000 TOKO`); behind any other number only a
  mark such as `DB` or `CR` may.

Everything else on the line gets the mask, so a number in the middle of the text never
passes as an "amount".
"""

import re
from dataclasses import dataclass

from bububook.parsers.values import MONTHS

MIN_MASKED_DIGITS = 6
_SEPARATOR = r"[ ._,:/\-]"
_NUMBER = re.compile(rf"\d(?:{_SEPARATOR}{{0,3}}\d){{{MIN_MASKED_DIGITS - 1},}}")

_MONTH_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
_DATE_IN_LINE = re.compile(
    r"(?i)(?<![\w/.*-])(?:"
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|(?P<a>\d{1,2})[-/](?P<b>\d{1,2})(?:[-/](?:\d{4}|\d{2}))?"
    r"|(?P<c>\d{1,2})\.(?P<d>\d{1,2})\.(?:\d{4}|\d{2})"
    rf"|\d{{1,2}}[- ]?(?:{_MONTH_NAMES})\.?(?:[- ,]+(?:\d{{4}}|\d{{2}}))?"
    r")(?![\w/*-])"
)
_AMOUNT_IN_LINE = re.compile(
    r"(?<![\w*.,/])(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d{4,7}(?:[.,]\d{1,2})?)"
    r"(?![\w*/]|[.,]\d)"
)
# `1.250.000,00` or `1,250,000.00`: the decimal mark differs from the thousands mark.
_DECIMAL_AMOUNT = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{1,2}|\d{1,3}(?:,\d{3})+\.\d{1,2}")
# `123.456.789.0`: the same mark all the way. No amount is written like this.
_SAME_MARK = re.compile(r"\d{1,3}(?:\.\d{3})+\.\d{1,2}|\d{1,3}(?:,\d{3})+,\d{1,2}")
_GROUPED = re.compile(r"\d{1,3}(?:[.,]\d{3})+")
_FOLLOWS_A_NUMBER = re.compile(rf"[\d*]{_SEPARATOR}{{0,3}}$")

# Amount, or debit, credit, and balance, with room for one more column.
MAX_CLOSING_AMOUNTS = 4
# Room for a mark such as ` DB ` or a table border between two closing numbers.
MAX_GAP_CHARS = 12
# From Rp1.000.000.000 a grouped number is as long as an account number.
LONG_NUMBER_DIGITS = 10
# A grouped number this long with words behind it (`123.456.789 BUDI`) is not an amount.
WORDS_MAY_FOLLOW_BELOW_DIGITS = 8
_MARKS_ONLY = re.compile(r"(?i)[ |()+\-]*(?:(?:db|cr|dr|d|k|c|rp|idr)\b\.?[ |()+\-]*)*")
# Stands in for a protected span: neither a digit nor a separator.
_HIDDEN = "#"

MAX_DESCRIPTION_CHARS = 200


@dataclass(frozen=True, slots=True)
class Span:
    """A piece of a line: where it is and what it says."""

    start: int
    end: int
    text: str


@dataclass(frozen=True, slots=True)
class StatementLine:
    # The line as it may be sent: same length, numbers masked.
    text: str
    has_date: bool
    # The amounts that were kept readable, left to right.
    amounts: tuple[Span, ...]
    # The dates that were kept readable, left to right.
    dates: tuple[Span, ...] = ()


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


def _is_day_and_month(first: str, second: str) -> bool:
    one, two = int(first), int(second)
    return (1 <= one <= 31 and 1 <= two <= 12) or (1 <= one <= 12 and 1 <= two <= 31)


def _dates(text: str) -> list[Span]:
    found: list[Span] = []
    for match in _DATE_IN_LINE.finditer(text):
        first = match.group("a") or match.group("c")
        second = match.group("b") or match.group("d")
        if first and second and not _is_day_and_month(first, second):
            continue
        found.append(Span(match.start(), match.end(), match.group(0)))
    return found


def _hide(text: str, spans: list[Span], filler: str) -> str:
    chars = list(text)
    for span in spans:
        chars[span.start : span.end] = filler * (span.end - span.start)
    return "".join(chars)


def _closes_the_line(value: str, before: str, *, last: bool) -> bool:
    """Whether a number near the end of a line may stay readable as an amount."""
    if _SAME_MARK.fullmatch(value):
        return False
    if _GROUPED.match(value):
        digits = sum(char.isdigit() for char in value)
        return digits < LONG_NUMBER_DIGITS or last
    # A plain number right after another number is the tail of a number in groups.
    return _FOLLOWS_A_NUMBER.search(before) is None


def _amounts(text: str) -> list[Span]:
    """The numbers of a line (dates already blanked) that are read as amounts."""
    matches = list(_AMOUNT_IN_LINE.finditer(text))
    kept = {
        index for index, match in enumerate(matches) if _DECIMAL_AMOUNT.fullmatch(match.group(0))
    }
    edge = len(text)
    closing = 0
    for index in range(len(matches) - 1, -1, -1):
        match = matches[index]
        gap = text[match.end() : edge]
        if (
            closing == MAX_CLOSING_AMOUNTS
            or len(gap) > MAX_GAP_CHARS
            or any(char.isdigit() or char == "*" for char in gap)
        ):
            break
        # Words may only follow a short number with thousands groups (`25.000 TOKO`): a
        # plain or a long number with words behind it is a reference, not an amount.
        digits = sum(char.isdigit() for char in match.group(0))
        short_grouped = digits < WORDS_MAY_FOLLOW_BELOW_DIGITS and _GROUPED.match(match.group(0))
        if not short_grouped and not _MARKS_ONLY.fullmatch(gap):
            break
        if index not in kept and not _closes_the_line(
            match.group(0), text[: match.start()], last=closing == 0
        ):
            break
        kept.add(index)
        edge = match.start()
        closing = closing + 1
    return [
        Span(matches[index].start(), matches[index].end(), matches[index].group(0))
        for index in sorted(kept)
    ]


def read_statement_line(text: str) -> StatementLine:
    """Mask a statement line and say which dates and amounts stayed readable."""
    dates = _dates(text)
    amounts = _amounts(_hide(text, dates, " "))
    # With the protected spans hidden, a masked number never runs into a date or an amount.
    open_text = _hide(text, [*dates, *amounts], _HIDDEN)
    chars = list(text)
    for match in _NUMBER.finditer(open_text):
        chars[match.start() : match.end()] = mask_keep_last4(match.group(0))
    return StatementLine("".join(chars), bool(dates), tuple(amounts), tuple(dates))


def mask_statement_line(text: str) -> str:
    """Hide account and card numbers in a statement line, keeping dates and amounts."""
    return read_statement_line(text).text


def mask_description(description: str) -> str:
    """A description that is safe to send: one line, numbers masked, bounded length."""
    text = " ".join(description.split())
    text = _NUMBER.sub(lambda match: mask_keep_last4(match.group(0)), text)
    return text[:MAX_DESCRIPTION_CHARS]
