"""AI and rules: the LOW findings of the Phase 3 review (P3-L1 to P3-L4)."""

import json
from collections.abc import Sequence
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.ai import anthropic_provider
from bububook.ai.anthropic_provider import AnthropicProvider
from bububook.ai.base import (
    AICategory,
    AIError,
    AIItem,
    AISuggestion,
    JsonChatProvider,
    categories_for,
    extract_json_object,
    json_objects,
    parse_categorize_answer,
)
from bububook.models import Category, Rule, Transaction
from bububook.models.enums import CategoryKind, TransactionType
from bububook.parsers.pdf_text import parse_extracted_json
from bububook.services.categorize import (
    MSG_REGEX_MATCHES_ALL,
    RulePatternError,
    categorize_transactions,
    compile_rule_pattern,
)

CATEGORIES = [
    AICategory(1, "Makanan & Minuman > Jajan & Kopi", CategoryKind.EXPENSE),
    AICategory(2, "Gaji", CategoryKind.INCOME),
    AICategory(3, "Tarik Tunai", CategoryKind.TRANSFER),
]
ITEMS = [
    AIItem(1, date(2026, 2, 2), -25_000, "KOPI CONTOH"),
    AIItem(2, date(2026, 2, 1), 5_000_000, "GAJI CONTOH"),
]
GOOD = '{"results": [{"id": 1, "category_id": 1, "scope": null, "confidence": 0.9}]}'

# --- P3-L1: which category names leave the machine -----------------------------------------


def test_categories_for_keeps_only_the_kinds_a_batch_can_use() -> None:
    assert [item.id for item in categories_for(CATEGORIES, [-1, -500])] == [1, 3]
    assert [item.id for item in categories_for(CATEGORIES, [700])] == [2, 3]
    assert [item.id for item in categories_for(CATEGORIES, [-1, 700])] == [1, 2, 3]
    assert categories_for(CATEGORIES, []) == []


class _Recorder:
    name = "rekam"
    enabled = True

    def __init__(self) -> None:
        self.calls: list[tuple[list[int], set[CategoryKind], list[str]]] = []

    def categorize(
        self, items: Sequence[AIItem], categories: Sequence[AICategory]
    ) -> list[AISuggestion]:
        self.calls.append(
            (
                [item.amount for item in items],
                {category.kind for category in categories},
                [category.name for category in categories],
            )
        )
        return []

    def extract_transactions(self, lines: Sequence[str], year_hint: int | None = None) -> str:
        raise AssertionError("not used")


def _add(session: Session, description: str, amount: int, number: int) -> None:
    session.add(
        Transaction(
            date=date(2026, 2, number),
            type=TransactionType.PENGELUARAN if amount < 0 else TransactionType.PEMASUKAN,
            amount=amount,
            description=description,
            dedup_hash=f"{number:064d}",
        )
    )


def test_a_batch_of_money_out_is_sent_without_the_income_categories(seeded: Session) -> None:
    seeded.add(Category(name="Proyek Rahasia Klien", kind=CategoryKind.INCOME))
    _add(seeded, "TIDAK DIKENAL SATU", -10_000, 1)
    _add(seeded, "TIDAK DIKENAL DUA", -20_000, 2)
    seeded.commit()
    recorder = _Recorder()
    categorize_transactions(seeded, recorder)
    assert len(recorder.calls) == 1
    amounts, kinds, names = recorder.calls[0]
    assert amounts == [-10_000, -20_000]
    assert kinds == {CategoryKind.EXPENSE, CategoryKind.TRANSFER}
    # A name the user typed for another kind of money stays on this machine.
    assert "Proyek Rahasia Klien" not in names
    assert "Gaji" not in names


def test_a_batch_of_money_in_is_sent_without_the_expense_categories(seeded: Session) -> None:
    _add(seeded, "TIDAK DIKENAL MASUK", 750_000, 1)
    seeded.commit()
    recorder = _Recorder()
    categorize_transactions(seeded, recorder)
    assert recorder.calls[0][1] == {CategoryKind.INCOME, CategoryKind.TRANSFER}


def test_a_mixed_batch_gets_every_kind(seeded: Session) -> None:
    _add(seeded, "TIDAK DIKENAL KELUAR", -10_000, 1)
    _add(seeded, "TIDAK DIKENAL MASUK", 750_000, 2)
    seeded.commit()
    recorder = _Recorder()
    categorize_transactions(seeded, recorder)
    assert recorder.calls[0][1] == set(CategoryKind)


# --- P3-L2: the retries of the Anthropic client are set here -------------------------------


def test_the_anthropic_client_is_built_with_our_own_retry_and_time_limits() -> None:
    provider = AnthropicProvider(api_key="test-key", model="model-contoh")
    client = provider._client
    assert client.max_retries == anthropic_provider.MAX_RETRIES == 1
    assert client.timeout == anthropic_provider.REQUEST_TIMEOUT_SECONDS


# --- P3-L3: a regex that matches everything ------------------------------------------------


@pytest.mark.parametrize("pattern", [".*", "x|", "", "(kopi)?", "^", "$", "a*", "(?:a|b)*"])
def test_a_new_regex_rule_that_matches_the_empty_text_is_refused(pattern: str) -> None:
    with pytest.raises(RulePatternError) as excinfo:
        compile_rule_pattern(pattern, is_regex=True, refuse_match_all=True)
    assert excinfo.value.message == MSG_REGEX_MATCHES_ALL


@pytest.mark.parametrize("pattern", [r"^parkir\s", "kopi?", "toko.*serba", r"\d+", "^.*kopi.*$"])
def test_a_regex_that_needs_some_text_is_accepted(pattern: str) -> None:
    assert compile_rule_pattern(pattern, is_regex=True, refuse_match_all=True) is not None


def test_a_stored_rule_keeps_working_as_it_was_made() -> None:
    assert compile_rule_pattern(".*", is_regex=True) is not None


@pytest.mark.parametrize("pattern", [".*", "x|", "(kopi)?"])
def test_the_api_refuses_a_match_all_rule_and_changes_no_transaction(
    client: TestClient, pattern: str
) -> None:
    from bububook.core.db import make_session_factory

    factory = make_session_factory(client.app.state.engine)  # type: ignore[attr-defined]
    with factory() as session:
        _add(session, "KOPI CONTOH", -25_000, 1)
        _add(session, "GAJI CONTOH", 5_000_000, 2)
        session.commit()
        categorize_transactions(session)
        before = session.execute(select(Transaction.id, Transaction.category_id)).all()
    hobby = next(
        item["id"] for item in client.get("/api/categories").json() if item["name"] == "Hiburan"
    )
    response = client.post(
        "/api/rules", json={"pattern": pattern, "is_regex": True, "category_id": hobby}
    )
    assert response.status_code == 422
    assert response.json()["detail"] == MSG_REGEX_MATCHES_ALL
    with factory() as session:
        assert session.execute(select(Transaction.id, Transaction.category_id)).all() == before
        assert session.scalars(select(Rule)).all() == []
    # The same text as a plain rule is an ordinary rule: it is looked for as written.
    plain = client.post("/api/rules", json={"pattern": pattern, "category_id": hobby})
    assert plain.status_code == 201, plain.text


# --- P3-L4: more than one object, or braces in the prose ------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        GOOD,
        f"```json\n{GOOD}\n```",
        f"Ini jawabannya: {GOOD} Semoga membantu.",
        f'blah {{"a":1}} {GOOD}',
        f"Saya pakai format {{id, category_id}} seperti diminta.\n{GOOD}",
        f"{GOOD}\n{{}}",
        f'{GOOD} {{"results": []}}',
        f'{{"catatan": "lihat {{ini}}"}} {GOOD}',
        f"{{ {GOOD}",
    ],
)
def test_the_first_object_that_is_the_agreed_json_is_taken(raw: str) -> None:
    assert parse_categorize_answer(raw, ITEMS, CATEGORIES) == [AISuggestion(1, 1, None, 0.9)]


@pytest.mark.parametrize(
    "raw",
    [
        "maaf, tidak bisa",
        "{",
        "{}",
        '{"a": 1} {"b": 2}',
        # What is nested inside an object that reads is never taken on its own.
        f'{{"jawaban": {GOOD}}}',
        '{"results": [{"id": 1, "category_id": 1, "confidence": 2}]}',
        '{"results": [], "extra": 1}',
    ],
)
def test_an_answer_without_the_agreed_json_is_still_an_error(raw: str) -> None:
    with pytest.raises(AIError):
        parse_categorize_answer(raw, ITEMS, CATEGORIES)


def test_json_objects_lists_the_top_level_objects_in_order() -> None:
    raw = 'a {x} {"a": {"b": 1}} b [1, {"c": 2}] {"d": "}"} {'
    assert list(json_objects(raw)) == ['{"a": {"b": 1}}', '{"c": 2}', '{"d": "}"}']
    assert list(json_objects("tanpa kurung")) == []


def test_extract_json_object_prefers_the_object_with_the_wanted_key() -> None:
    wanted = '{"transactions": []}'
    assert extract_json_object(f'{{"a": 1}} {wanted}', "transactions") == wanted
    assert extract_json_object(f"```json\n{wanted}\n```", "transactions") == wanted
    assert extract_json_object('teks {"a": 1} lagi', "transactions") == '{"a": 1}'
    assert extract_json_object('teks {"a": 1} lagi') == '{"a": 1}'
    assert extract_json_object("  tidak ada  ") == "tidak ada"


class _Scripted(JsonChatProvider):
    def __init__(self, answer: str) -> None:
        self.answer = answer

    def complete(self, system: str, user: str) -> str:
        return self.answer


def test_a_statement_answer_with_a_stray_object_before_it_is_still_read() -> None:
    answer = json.dumps(
        {"transactions": [{"date": "2026-02-02", "amount": -25000, "description": "KOPI CONTOH"}]}
    )
    provider = _Scripted(f'Catatan: {{"baris": 1}}\n```json\n{answer}\n```')
    rows = parse_extracted_json(provider.extract_transactions(["02/02/2026 KOPI CONTOH 25.000"]))
    assert [(row.date, row.amount) for row in rows] == [(date(2026, 2, 2), -25_000)]
