"""Categorization (build spec 7.2).

Order: user rules, then the built-in keyword rules, then AI (batches of at most 50,
strict JSON), then the fallback category `Lainnya`. A category the user picked by hand
is never touched.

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
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, or_, select, update
from sqlalchemy.orm import Session

from bububook.ai.base import MAX_BATCH, AICategory, AIError, AIItem, AIProvider, kind_fits
from bububook.core.db import utcnow
from bububook.models import Category, Rule, Setting, Transaction
from bububook.models.enums import CategorizedBy, CategoryKind, Scope, TransactionType
from bububook.services.keyword_rules import KEYWORD_RULES
from bububook.services.seed import FALLBACK_CATEGORY_NAME

logger = logging.getLogger(__name__)

FALLBACK_INCOME_CATEGORY_NAME = "Pemasukan Lainnya"
CONFIDENCE_USER_RULE = 1.0
CONFIDENCE_KEYWORD = 0.9
CONFIDENCE_FALLBACK = 0.0
CHUNK = 1000
BACKFILL_FLAG = "categorize.backfill"
MSG_AI_UNEXPECTED = "AI gagal dipakai karena kesalahan tak terduga ({kind})."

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
            return self.regex.search(folded) is not None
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


def compile_rule_pattern(pattern: str, *, is_regex: bool) -> re.Pattern[str] | None:
    """The compiled regular expression of a regex rule. Raises `re.error` when it is broken."""
    return re.compile(pattern, re.IGNORECASE) if is_regex else None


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
        by_name.setdefault((category.name.casefold(), category.kind), category.id)

    user_rules: list[_UserRule] = []
    for rule in session.scalars(select(Rule).order_by(Rule.priority.desc(), Rule.id)):
        kind = kinds.get(rule.category_id)
        if kind is None:
            continue
        try:
            regex = compile_rule_pattern(rule.pattern, is_regex=rule.is_regex)
        except re.error:
            continue  # a rule that can no longer be read never matches
        needle = None if rule.is_regex else fold(rule.pattern)
        if regex is None and not needle:
            continue
        user_rules.append(_UserRule(rule.category_id, kind, rule.scope, needle, regex))

    keyword_targets: dict[str, tuple[int, CategoryKind]] = {}
    for name, kind, words in KEYWORD_RULES:
        category_id = by_name.get((name.casefold(), kind))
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
        fallback={
            True: by_name.get((FALLBACK_CATEGORY_NAME.casefold(), CategoryKind.EXPENSE)),
            False: by_name.get((FALLBACK_INCOME_CATEGORY_NAME.casefold(), CategoryKind.INCOME)),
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
        try:
            suggestions = ai.categorize(items, catalog.ai_categories)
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
        scope = decision.scope or row.scope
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
        Transaction.category_id,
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
            if row.id not in decisions:
                decisions[row.id] = _Decision(
                    catalog.fallback[row.amount < 0], None, None, CONFIDENCE_FALLBACK
                )
                summary.fallback += 1
        _write(session, rows, decisions)
    # Rows were changed behind the back of the ORM: make loaded transactions read again.
    for instance in list(session.identity_map.values()):
        if isinstance(instance, Transaction):
            session.expire(instance)
    logger.info(
        "categorize: %d examined, %d rule, %d keyword, %d ai, %d fallback",
        summary.examined,
        summary.by_rule,
        summary.by_keyword,
        summary.by_ai,
        summary.fallback,
    )
    return summary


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
