"""Categorization (build spec 7.2).

Order: user rules, then the built-in keyword rules, then AI (batches of at most 50,
strict JSON), then the fallback category (`services/fallbacks.py`). A category the user
picked by hand is never touched.

How a row records where its category came from:

- `categorized_by = rule`: a user rule (confidence 1.0) or a built-in keyword (0.9)
- `categorized_by = ai`: the AI provider, with the confidence it reported
- `categorized_by = user`: the user's own choice
- `categorized_by` empty: nothing matched, so the row sits in the fallback category and
  is picked up again by the next run (new rules, or AI switched on later)

Privacy: this module logs counts only. The AI provider gets date, amount, and masked
description of each row (see `ai/base.py`), nothing else.
"""

import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from re import _constants as sre_constants  # type: ignore[attr-defined]
from re import _parser as sre_parser  # type: ignore[attr-defined]
from typing import Any

from sqlalchemy import ColumnElement, or_, select, update
from sqlalchemy.orm import Session

from bububook.ai.base import (
    MAX_BATCH,
    AICategory,
    AIError,
    AIItem,
    AIProvider,
    categories_for,
    kind_fits,
)
from bububook.core.db import utcnow
from bububook.models import Category, Rule, Setting, Transaction
from bububook.models.enums import CategorizedBy, CategoryKind, Scope, TransactionType
from bububook.services.fallbacks import fallback_ids
from bububook.services.keyword_rules import KEYWORD_RULES
from bububook.services.ledger import sync_ledger
from bububook.services.names import name_key

logger = logging.getLogger(__name__)

CONFIDENCE_USER_RULE = 1.0
CONFIDENCE_KEYWORD = 0.9
CONFIDENCE_FALLBACK = 0.0
CHUNK = 1000
BACKFILL_FLAG = "categorize.backfill"
MSG_AI_UNEXPECTED = "AI gagal dipakai karena kesalahan tak terduga ({kind})."

# A regex rule is checked before it is used (see `compile_rule_pattern`).
MAX_REGEX_CHARS = 100
# A regex rule reads at most this much of a description.
MAX_MATCH_CHARS = 200
# How many ways the repeats of one pattern may be combined: room for two open repeats
# (`.*`, `\w+`) and a few short ones. Beyond it a match can take seconds per row.
MAX_REGEX_COST = 5 * MAX_MATCH_CHARS * MAX_MATCH_CHARS
MSG_REGEX_INVALID = "Pola regex ini tidak valid."
MSG_REGEX_MATCHES_ALL = (
    "Pola regex ini cocok dengan teks kosong, jadi akan cocok dengan semua transaksi. "
    "Tulis pola yang mengharuskan setidaknya satu kata atau angka, misalnya ^parkir."
)
MSG_REGEX_TOO_LONG = f"Pola regex paling panjang {MAX_REGEX_CHARS} karakter."
MSG_REGEX_SLOW = (
    "Pola regex ini bisa membuat pencocokan sangat lambat. Jangan menaruh pengulangan "
    "atau pilihan (|) di dalam pengulangan, misalnya (a+)+, dan pakai paling banyak dua "
    "pengulangan bebas seperti .* atau \\w+."
)
_REPEATS = (
    sre_constants.MAX_REPEAT,
    sre_constants.MIN_REPEAT,
    sre_constants.POSSESSIVE_REPEAT,
)

# Only these come out of a statement; `setoran` and `transfer` rows are the user's own.
_AUTO_TYPES = (TransactionType.PEMASUKAN, TransactionType.PENGELUARAN)


class Mode(StrEnum):
    # Rows nobody has categorized yet, including the ones parked in the fallback category.
    PENDING = "pending"
    # Every row except the ones the user categorized by hand.
    ALL = "all"


@dataclass(slots=True)
class CategorizeSummary:
    examined: int = 0
    by_rule: int = 0
    by_keyword: int = 0
    by_ai: int = 0
    fallback: int = 0
    # Rows that kept the category an earlier AI run gave them (mode `all` only).
    kept_ai: int = 0
    # Set when the AI step stopped early; the rows it did not reach are in `fallback`.
    ai_error: str | None = None


def fold(text: str) -> str:
    """Case and spacing never decide whether a rule matches."""
    return " ".join(text.casefold().split())


@dataclass(frozen=True, slots=True)
class _UserRule:
    category_id: int
    kind: CategoryKind
    scope: Scope | None
    needle: str | None
    regex: re.Pattern[str] | None

    def matches(self, folded: str) -> bool:
        if self.regex is not None:
            return self.regex.search(folded[:MAX_MATCH_CHARS]) is not None
        return self.needle is not None and self.needle in folded


@dataclass(frozen=True, slots=True)
class _Decision:
    category_id: int | None
    scope: Scope | None
    categorized_by: CategorizedBy | None
    confidence: float


@dataclass(slots=True)
class _Catalog:
    kinds: dict[int, CategoryKind]
    user_rules: list[_UserRule]
    # One pattern per direction of money; the keyword that matched maps to a category.
    keyword_patterns: dict[bool, re.Pattern[str] | None]
    keyword_targets: dict[str, tuple[int, CategoryKind]]
    fallback: dict[bool, int | None]
    ai_categories: list[AICategory] = field(default_factory=list)

    def user_rule(self, folded: str, amount: int) -> _UserRule | None:
        for rule in self.user_rules:
            if kind_fits(rule.kind, amount) and rule.matches(folded):
                return rule
        return None

    def keyword(self, folded: str, amount: int) -> int | None:
        pattern = self.keyword_patterns[amount < 0]
        if pattern is None:
            return None
        best: str | None = None
        for match in pattern.finditer(folded):
            if best is None or len(match.group(0)) > len(best):
                best = match.group(0)
        return self.keyword_targets[best][0] if best is not None else None


class RulePatternError(ValueError):
    """A regex rule that cannot be used. `message` is shown to the user (Bahasa Indonesia)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _subpatterns(value: Any) -> Iterator[Any]:
    if isinstance(value, sre_parser.SubPattern):
        yield value
    elif isinstance(value, tuple | list):
        for item in value:
            yield from _subpatterns(item)


def _regex_cost(node: Any, *, repeated: bool) -> int:
    """Roughly how many ways the repeats in `node` can share out a description.

    Raises RulePatternError for a repeat or an alternation inside a repeat: that is the
    shape that makes matching take exponential time (`(a+)+`, `(a|aa)*`, `(\\w+\\s?)+`).
    """
    cost = 1
    for op, value in node.data:
        if op in _REPEATS:
            low, high, body = value
            choices = min(int(high), MAX_MATCH_CHARS) - min(int(low), MAX_MATCH_CHARS) + 1
            if repeated and choices > 1:
                raise RulePatternError(MSG_REGEX_SLOW)
            cost *= choices * _regex_cost(body, repeated=repeated or high > 1)
        elif op is sre_constants.BRANCH:
            if repeated:
                raise RulePatternError(MSG_REGEX_SLOW)
            cost *= sum(_regex_cost(item, repeated=False) for item in value[1])
        else:
            for item in _subpatterns(value):
                cost *= _regex_cost(item, repeated=repeated)
        if cost > MAX_REGEX_COST:
            raise RulePatternError(MSG_REGEX_SLOW)
    return cost


def compile_rule_pattern(
    pattern: str, *, is_regex: bool, refuse_match_all: bool = False
) -> re.Pattern[str] | None:
    """The compiled regular expression of a regex rule, or None for a plain-text rule.

    Raises RulePatternError when the pattern is broken, too long, or of a shape that can
    take very long to match (catastrophic backtracking). Python's `re` has no timeout and
    a running match cannot be stopped, so such a pattern is refused before it ever runs,
    both when a rule is created and when stored rules are loaded.

    `refuse_match_all` is for a new rule: a pattern that matches the empty text (`.*`,
    `x|`, `kopi?` is fine, `(kopi)?` is not) matches every description there is, and a
    new rule is applied to all existing transactions at once. A rule stored before this
    check keeps working as its owner made it.
    """
    if not is_regex:
        return None
    if len(pattern) > MAX_REGEX_CHARS:
        raise RulePatternError(MSG_REGEX_TOO_LONG)
    try:
        tree = sre_parser.parse(pattern, re.IGNORECASE)
        compiled = re.compile(pattern, re.IGNORECASE)
        _regex_cost(tree, repeated=False)
    except (re.error, OverflowError, RecursionError, MemoryError) as exc:
        raise RulePatternError(MSG_REGEX_INVALID) from exc
    if refuse_match_all and compiled.search("") is not None:
        raise RulePatternError(MSG_REGEX_MATCHES_ALL)
    return compiled


def _keyword_pattern(words: Sequence[str]) -> re.Pattern[str] | None:
    if not words:
        return None
    # Longest first, so `shopee food` is found before `shopee` at the same place.
    ordered = sorted(set(words), key=lambda word: (-len(word), word))
    body = "|".join(re.escape(word) for word in ordered)
    return re.compile(rf"(?<![a-z0-9])(?:{body})(?![a-z0-9])")


def load_catalog(session: Session) -> _Catalog:
    categories = session.scalars(select(Category).order_by(Category.id)).all()
    kinds = {category.id: category.kind for category in categories}
    names = {category.id: category.name for category in categories}

    by_name: dict[tuple[str, CategoryKind], int] = {}
    for category in categories:
        by_name.setdefault((name_key(category.name), category.kind), category.id)

    user_rules: list[_UserRule] = []
    for rule in session.scalars(select(Rule).order_by(Rule.priority.desc(), Rule.id)):
        kind = kinds.get(rule.category_id)
        if kind is None:
            continue
        try:
            regex = compile_rule_pattern(rule.pattern, is_regex=rule.is_regex)
        except RulePatternError:
            continue  # a rule that is broken or unsafe to run never matches
        needle = None if rule.is_regex else fold(rule.pattern)
        if regex is None and not needle:
            continue
        user_rules.append(_UserRule(rule.category_id, kind, rule.scope, needle, regex))

    keyword_targets: dict[str, tuple[int, CategoryKind]] = {}
    for name, kind, words in KEYWORD_RULES:
        category_id = by_name.get((name_key(name), kind))
        if category_id is None:
            continue  # the user renamed or removed this category
        for word in words:
            keyword_targets.setdefault(fold(word), (category_id, kind))
    keyword_patterns = {
        money_out: _keyword_pattern(
            [
                word
                for word, (_, kind) in keyword_targets.items()
                if kind_fits(kind, -1 if money_out else 1)
            ]
        )
        for money_out in (True, False)
    }

    fallbacks = fallback_ids(session)
    parents = {category.id: category.parent_id for category in categories}
    ai_categories = [
        AICategory(
            id=category.id,
            name=(
                f"{names[parent]} > {category.name}"
                if (parent := parents[category.id]) is not None and parent in names
                else category.name
            ),
            kind=category.kind,
        )
        for category in categories
    ]
    return _Catalog(
        kinds=kinds,
        user_rules=user_rules,
        keyword_patterns=keyword_patterns,
        keyword_targets=keyword_targets,
        # By recorded id, never by name: the user may have renamed them.
        fallback={
            True: fallbacks.get(CategoryKind.EXPENSE),
            False: fallbacks.get(CategoryKind.INCOME),
        },
        ai_categories=ai_categories,
    )


def _conditions(mode: Mode, import_file_id: int | None) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [
        Transaction.type.in_(_AUTO_TYPES),
        Transaction.amount != 0,
    ]
    if mode == Mode.PENDING:
        conditions.append(Transaction.categorized_by.is_(None))
    else:
        conditions.append(
            or_(
                Transaction.categorized_by.is_(None),
                Transaction.categorized_by != CategorizedBy.USER,
            )
        )
    if import_file_id is not None:
        conditions.append(Transaction.import_file_id == import_file_id)
    return conditions


def _ask_ai(
    ai: AIProvider,
    catalog: _Catalog,
    rows: Sequence[Any],
    decisions: dict[int, _Decision],
    summary: CategorizeSummary,
) -> None:
    """Send the rows no rule matched, 50 at a time. Stops at the first failed call."""
    for start in range(0, len(rows), MAX_BATCH):
        batch = rows[start : start + MAX_BATCH]
        # The provider sees a position in the batch, never a database id.
        items = [
            AIItem(id=index, date=row.date, amount=row.amount, description=row.description)
            for index, row in enumerate(batch, start=1)
        ]
        # Only the categories this batch can use leave the machine (see `categories_for`).
        usable = categories_for(catalog.ai_categories, (row.amount for row in batch))
        try:
            suggestions = ai.categorize(items, usable)
        except AIError as exc:
            summary.ai_error = exc.message
            logger.warning("categorize: AI step stopped (%s)", type(exc).__name__)
            return
        except Exception as exc:
            # The exception text may quote a description, so only its type is kept.
            summary.ai_error = MSG_AI_UNEXPECTED.format(kind=type(exc).__name__)
            logger.error("categorize: AI step failed with %s", type(exc).__name__)
            return
        for suggestion in suggestions:
            if not 1 <= suggestion.id <= len(batch):
                continue
            row = batch[suggestion.id - 1]
            kind = catalog.kinds.get(suggestion.category_id)
            if kind is None or not kind_fits(kind, row.amount) or row.id in decisions:
                continue
            # A scope the AI guessed only replaces the default one.
            scope = suggestion.scope if row.scope == Scope.PRIBADI else None
            decisions[row.id] = _Decision(
                suggestion.category_id,
                scope,
                CategorizedBy.AI,
                min(max(suggestion.confidence, 0.0), 1.0),
            )
            summary.by_ai += 1


def _write(session: Session, rows: Sequence[Any], decisions: dict[int, _Decision]) -> None:
    now = utcnow()
    updates: list[dict[str, Any]] = []
    for row in rows:
        decision = decisions.get(row.id)
        if decision is None:
            continue
        # A scope the user set by hand holds, like a category the user picked.
        scope = row.scope if row.scope_set_by_user else decision.scope or row.scope
        if (
            row.category_id == decision.category_id
            and row.categorized_by == decision.categorized_by
            and row.scope == scope
            and row.confidence == decision.confidence
        ):
            continue
        updates.append(
            {
                "id": row.id,
                "category_id": decision.category_id,
                # A new category may draw from another Pos Dana: the ledger sync
                # that follows stamps the fund again.
                "fund_id": row.fund_id if row.category_id == decision.category_id else None,
                "scope": scope,
                "categorized_by": decision.categorized_by,
                "confidence": decision.confidence,
                "updated_at": now,
            }
        )
    if updates:
        session.execute(update(Transaction), updates)
    session.commit()


def categorize_transactions(
    session: Session,
    ai: AIProvider | None = None,
    *,
    mode: Mode = Mode.PENDING,
    import_file_id: int | None = None,
    user_rules_only: bool = False,
) -> CategorizeSummary:
    """Categorize the rows that `mode` selects. Commits as it goes.

    `user_rules_only` applies the user's rules and leaves every other row as it is; it
    is how a new rule reaches the transactions that already exist.
    """
    # Bring pending changes of the caller to the database before rows are read in bulk.
    session.flush()
    catalog = load_catalog(session)
    summary = CategorizeSummary()
    conditions = _conditions(mode, import_file_id)
    use_ai = ai is not None and ai.enabled and not user_rules_only
    columns = (
        Transaction.id,
        Transaction.date,
        Transaction.amount,
        Transaction.description,
        Transaction.scope,
        Transaction.scope_set_by_user,
        Transaction.category_id,
        Transaction.fund_id,
        Transaction.categorized_by,
        Transaction.confidence,
    )
    last_id = 0
    while True:
        rows = session.execute(
            select(*columns)
            .where(*conditions, Transaction.id > last_id)
            .order_by(Transaction.id)
            .limit(CHUNK)
        ).all()
        if not rows:
            break
        last_id = rows[-1].id
        summary.examined += len(rows)
        decisions: dict[int, _Decision] = {}
        unmatched: list[Any] = []
        for row in rows:
            folded = fold(row.description)
            rule = catalog.user_rule(folded, row.amount)
            if rule is not None:
                decisions[row.id] = _Decision(
                    rule.category_id, rule.scope, CategorizedBy.RULE, CONFIDENCE_USER_RULE
                )
                summary.by_rule += 1
                continue
            if user_rules_only:
                continue
            category_id = catalog.keyword(folded, row.amount)
            if category_id is not None:
                decisions[row.id] = _Decision(
                    category_id, None, CategorizedBy.RULE, CONFIDENCE_KEYWORD
                )
                summary.by_keyword += 1
            else:
                unmatched.append(row)
        if use_ai and ai is not None and summary.ai_error is None and unmatched:
            _ask_ai(ai, catalog, unmatched, decisions, summary)
        for row in unmatched:
            if row.id in decisions:
                continue
            if row.categorized_by == CategorizedBy.AI and row.category_id in catalog.kinds:
                # An earlier AI answer is kept when this run has nothing better: a run
                # without AI, or one whose AI call failed, must not throw it away.
                summary.kept_ai += 1
                continue
            decisions[row.id] = _Decision(
                catalog.fallback[row.amount < 0], None, None, CONFIDENCE_FALLBACK
            )
            summary.fallback += 1
        _write(session, rows, decisions)
    # Incomes get their allocations and re-categorized expenses their Pos Dana. This
    # also makes loaded transactions read again (rows were changed in bulk).
    sync_ledger(session)
    logger.info(
        "categorize: %d examined, %d rule, %d keyword, %d ai, %d fallback",
        summary.examined,
        summary.by_rule,
        summary.by_keyword,
        summary.by_ai,
        summary.fallback,
    )
    return summary


def categorize_one(
    session: Session, transaction: Transaction, ai: AIProvider | None = None
) -> None:
    """Categorize one row that was just recorded by hand without a category.

    The same order as a run over many rows: user rules, keywords, AI when it is on,
    then the fallback category. Only this row is looked at (and only this row is sent
    to the AI provider), so recording stays quick however many rows wait in the
    fallback. Does not commit and does not touch the ledger: the caller calls
    `ledger.refresh_transaction` afterwards. The transaction must have its id (flushed).
    """
    if transaction.type not in _AUTO_TYPES or transaction.amount == 0:
        return
    catalog = load_catalog(session)
    summary = CategorizeSummary(examined=1)
    folded = fold(transaction.description)
    decision: _Decision | None = None
    rule = catalog.user_rule(folded, transaction.amount)
    if rule is not None:
        decision = _Decision(rule.category_id, rule.scope, CategorizedBy.RULE, CONFIDENCE_USER_RULE)
        summary.by_rule = 1
    elif (category_id := catalog.keyword(folded, transaction.amount)) is not None:
        decision = _Decision(category_id, None, CategorizedBy.RULE, CONFIDENCE_KEYWORD)
        summary.by_keyword = 1
    elif ai is not None and ai.enabled:
        decisions: dict[int, _Decision] = {}
        _ask_ai(ai, catalog, [transaction], decisions, summary)
        decision = decisions.get(transaction.id)
    if decision is None:
        decision = _Decision(
            catalog.fallback[transaction.amount < 0], None, None, CONFIDENCE_FALLBACK
        )
        summary.fallback = 1
    transaction.category_id = decision.category_id
    transaction.categorized_by = decision.categorized_by
    transaction.confidence = decision.confidence
    if not transaction.scope_set_by_user and decision.scope is not None:
        transaction.scope = decision.scope
    logger.info(
        "categorize: one record, %d rule, %d keyword, %d ai, %d fallback",
        summary.by_rule,
        summary.by_keyword,
        summary.by_ai,
        summary.fallback,
    )


def backfill_once(session: Session) -> CategorizeSummary | None:
    """Categorize rows from before categorization existed. Runs once per database.

    Rules and keywords only: nothing is sent to an AI provider just because the app
    started. `POST /api/categorize` or `bububook categorize` runs the AI step on demand.
    """
    if session.scalar(select(Setting.id).where(Setting.key == BACKFILL_FLAG)) is not None:
        return None
    summary = categorize_transactions(session, None, mode=Mode.PENDING)
    session.add(Setting(key=BACKFILL_FLAG, value="1"))
    session.commit()
    return summary


def suggest_rule_pattern(description: str) -> str | None:
    """A substring of the description that could become a rule, or None.

    The longest run of words without digits: reference numbers, dates, and amounts
    change from one transaction to the next, the merchant words do not.
    """
    best: list[str] = []
    run: list[str] = []
    for word in [*fold(description).split(), "0"]:
        if any(char.isdigit() for char in word):
            if len(" ".join(run)) > len(" ".join(best)):
                best = run
            run = []
        else:
            run.append(word)
    pattern = " ".join(best).strip(" .,;:-/")
    return pattern if len(pattern) >= 3 else None
