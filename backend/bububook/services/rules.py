"""User rules: a pattern in the description decides the category (and the scope).

Rules are tried by priority (highest first), then oldest first. They run before the
built-in keywords and before AI.
"""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.models import Category, Rule
from bububook.schemas.rules import RuleCreate
from bububook.services.categorize import (
    Mode,
    RulePatternError,
    categorize_transactions,
    compile_rule_pattern,
    fold,
)
from bububook.services.errors import ConflictError, InvalidInputError, NotFoundError


def list_rules(session: Session) -> Sequence[Rule]:
    return session.scalars(select(Rule).order_by(Rule.priority.desc(), Rule.id)).all()


def get_rule(session: Session, rule_id: int) -> Rule:
    rule = session.get(Rule, rule_id)
    if rule is None:
        raise NotFoundError("Aturan tidak ditemukan.")
    return rule


def find_rule(session: Session, pattern: str, *, is_regex: bool) -> Rule | None:
    """The rule with the same pattern, ignoring case and spacing for plain text."""
    wanted = pattern if is_regex else fold(pattern)
    for rule in session.scalars(select(Rule).where(Rule.is_regex.is_(is_regex))):
        if (rule.pattern if is_regex else fold(rule.pattern)) == wanted:
            return rule
    return None


def create_rule(session: Session, data: RuleCreate) -> tuple[Rule, int]:
    """Save a rule. Returns it with the number of existing transactions it recategorized."""
    if session.get(Category, data.category_id) is None:
        raise InvalidInputError("Kategori tidak ditemukan.")
    if data.is_regex:
        try:
            compile_rule_pattern(data.pattern, is_regex=True, refuse_match_all=True)
        except RulePatternError as exc:
            raise InvalidInputError(exc.message) from exc
    if find_rule(session, data.pattern, is_regex=data.is_regex) is not None:
        raise ConflictError("Aturan dengan pola ini sudah ada.")
    rule = Rule(
        pattern=data.pattern,
        is_regex=data.is_regex,
        category_id=data.category_id,
        scope=data.scope,
        priority=data.priority,
    )
    session.add(rule)
    session.commit()
    applied = 0
    if data.apply_to_existing:
        applied = categorize_transactions(
            session, None, mode=Mode.ALL, user_rules_only=True
        ).by_rule
    return rule, applied


def delete_rule(session: Session, rule_id: int) -> None:
    """Remove a rule. Transactions it categorized keep their category."""
    session.delete(get_rule(session, rule_id))
    session.commit()
