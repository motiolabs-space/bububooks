"""Categorization order: user rules, built-in keywords, AI (batched), fallback."""

from collections.abc import Sequence
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.ai.base import MAX_BATCH, AICategory, AIError, AIItem, AISuggestion
from bububook.ai.none_provider import NoneProvider
from bububook.core.settings import Settings
from bububook.models import Category, Rule, Transaction
from bububook.models.enums import CategorizedBy, CategoryKind, Scope, TransactionType
from bububook.services import imports
from bububook.services.categorize import (
    Mode,
    backfill_once,
    categorize_transactions,
    suggest_rule_pattern,
)
from bububook.services.keyword_rules import KEYWORD_RULES
from bububook.services.seed import EXPENSE_CATEGORIES, INCOME_CATEGORIES, TRANSFER_CATEGORIES
from tests.import_fixtures import SIMPLE_CSV, FakeExtractor, write_text

_counter = 0


def _category(session: Session, name: str) -> int:
    return session.scalars(select(Category.id).where(Category.name == name)).one()


def _add(
    session: Session,
    description: str,
    amount: int = -25_000,
    *,
    category: str | None = None,
    by: CategorizedBy | None = None,
    scope: Scope = Scope.PRIBADI,
    kind: TransactionType | None = None,
) -> Transaction:
    global _counter
    _counter += 1
    transaction = Transaction(
        date=date(2026, 2, 1),
        type=kind or (TransactionType.PEMASUKAN if amount > 0 else TransactionType.PENGELUARAN),
        amount=amount,
        description=description,
        scope=scope,
        category_id=_category(session, category) if category else None,
        categorized_by=by,
        dedup_hash=f"test-{_counter}",
    )
    session.add(transaction)
    session.commit()
    return transaction


def _rule(session: Session, pattern: str, category: str, **values: object) -> Rule:
    rule = Rule(pattern=pattern, category_id=_category(session, category), **values)
    session.add(rule)
    session.commit()
    return rule


def _name(session: Session, transaction: Transaction) -> str | None:
    session.refresh(transaction)
    if transaction.category_id is None:
        return None
    return session.get_one(Category, transaction.category_id).name


# --- the order ----------------------------------------------------------------------------


def test_user_rule_then_keyword_then_ai_then_fallback(seeded: Session) -> None:
    _rule(seeded, "kopi contoh", "Hiburan")
    by_rule = _add(seeded, "QR KOPI  CONTOH 0212")
    by_keyword = _add(seeded, "INDOMARET CONTOH 55")
    by_ai = _add(seeded, "TOKO SERBA ADA")
    nothing = _add(seeded, "XYZ 123")
    ai = FakeExtractor(suggest={"serba": _category(seeded, "Kebutuhan Rumah")})

    summary = categorize_transactions(seeded, ai)

    assert (summary.examined, summary.by_rule, summary.by_keyword) == (4, 1, 1)
    assert (summary.by_ai, summary.fallback, summary.ai_error) == (1, 1, None)
    assert _name(seeded, by_rule) == "Hiburan"
    assert (by_rule.categorized_by, by_rule.confidence) == (CategorizedBy.RULE, 1.0)
    assert _name(seeded, by_keyword) == "Belanja Dapur"
    assert (by_keyword.categorized_by, by_keyword.confidence) == (CategorizedBy.RULE, 0.9)
    assert _name(seeded, by_ai) == "Kebutuhan Rumah"
    assert (by_ai.categorized_by, by_ai.confidence) == (CategorizedBy.AI, 0.75)
    assert _name(seeded, nothing) == "Lainnya"
    assert (nothing.categorized_by, nothing.confidence) == (None, 0.0)
    # Only what no rule matched went to the AI.
    assert [[item.description for item in batch] for batch in ai.batches] == [
        ["TOKO SERBA ADA", "XYZ 123"]
    ]


def test_without_ai_everything_still_gets_a_category(seeded: Session) -> None:
    expense = _add(seeded, "TIDAK DIKENAL")
    income = _add(seeded, "SETORAN TIDAK DIKENAL", 100_000)
    salary = _add(seeded, "GAJI BULAN INI", 5_000_000)
    for provider in (None, NoneProvider()):
        summary = categorize_transactions(seeded, provider, mode=Mode.ALL)
        assert (summary.by_keyword, summary.by_ai, summary.fallback) == (1, 0, 2)
    assert _name(seeded, expense) == "Lainnya"
    assert _name(seeded, income) == "Pemasukan Lainnya"
    assert _name(seeded, salary) == "Gaji"


def test_the_fallback_is_empty_when_its_category_is_gone(seeded: Session) -> None:
    seeded.delete(seeded.get_one(Category, _category(seeded, "Lainnya")))
    seeded.commit()
    transaction = _add(seeded, "TIDAK DIKENAL")
    categorize_transactions(seeded)
    assert _name(seeded, transaction) is None


# --- user rules ---------------------------------------------------------------------------


def test_rules_are_tried_by_priority_then_age(seeded: Session) -> None:
    _rule(seeded, "contoh", "Hiburan")
    _rule(seeded, "toko contoh", "Pakaian", priority=5)
    _rule(seeded, "toko", "Kesehatan", priority=5)
    transaction = _add(seeded, "TOKO CONTOH")
    categorize_transactions(seeded)
    assert _name(seeded, transaction) == "Pakaian"


def test_regex_rules_and_rule_scope(seeded: Session) -> None:
    _rule(seeded, r"^inv[-/ ]?\d+", "Kebutuhan Rumah", is_regex=True, scope=Scope.BISNIS)
    _rule(seeded, "(rusak", "Hiburan", is_regex=True)  # cannot be compiled: never matches
    match = _add(seeded, "INV-2291 Bahan Kemasan")
    other = _add(seeded, "Bayar INV-2291")
    categorize_transactions(seeded)
    assert _name(seeded, match) == "Kebutuhan Rumah"
    assert match.scope == Scope.BISNIS
    assert _name(seeded, other) == "Lainnya"
    assert other.scope == Scope.PRIBADI


def test_a_rule_only_applies_to_money_moving_the_right_way(seeded: Session) -> None:
    _rule(seeded, "toko contoh", "Pakaian")
    _rule(seeded, "pindah dana", "Transfer Antar Rekening")
    refund = _add(seeded, "TOKO CONTOH REFUND 77", 50_000)
    out = _add(seeded, "PINDAH DANA KE TABUNGAN")
    back = _add(seeded, "PINDAH DANA DARI TABUNGAN", 100_000)
    categorize_transactions(seeded)
    assert _name(seeded, refund) == "Pemasukan Lainnya"  # the keyword `refund`
    assert _name(seeded, out) == "Transfer Antar Rekening"
    assert _name(seeded, back) == "Transfer Antar Rekening"
    assert back.type == TransactionType.PEMASUKAN  # the type is never changed


# --- built-in keywords --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("description", "amount", "expected"),
    [
        ("QRIS KOPI KENANGAN GRAND INDONESIA", -28_000, "Jajan & Kopi"),
        ("GOFOOD AYAM GEPREK", -35_000, "Makan di Luar"),
        ("SHOPEE FOOD PESANAN 991", -40_000, "Makan di Luar"),
        ("SHOPEE 2211ABC", -150_000, "Belanja Online"),
        ("GOJEK*GORIDE", -18_000, "Transportasi Online"),
        ("SPBU PERTAMINA 34.123", -100_000, "Bensin"),
        ("TOKEN LISTRIK PLN", -200_000, "Listrik"),
        ("PEMBELIAN PULSA TELKOMSEL", -50_000, "Internet & Pulsa"),
        ("BPJS KESEHATAN 8888", -150_000, "Asuransi Kesehatan"),
        ("PREMI ASURANSI", -300_000, "Asuransi"),
        ("ZAKAT PENGHASILAN", -250_000, "Zakat"),
        ("APOTEK SEHAT", -45_000, "Dokter & Obat"),
        ("TARIK TUNAI ATM", -500_000, "Tarik Tunai"),
        ("TOP UP E-WALLET", -100_000, "Isi Saldo Dompet Digital"),
        ("TOP UP MASUK", 100_000, "Isi Saldo Dompet Digital"),
        ("PAYROLL PT CONTOH", 7_000_000, "Gaji"),
        ("THR 2026", 5_000_000, "Bonus & THR"),
        ("BUNGA TABUNGAN", 1_200, "Pemasukan Lainnya"),
        # whole words only, and never an expense category for money coming in
        ("KOPIAH HAJI", -30_000, "Lainnya"),
        ("STOLEN TOLERANSI", -30_000, "Lainnya"),
        ("SHOPEE PENCAIRAN", 90_000, "Pemasukan Lainnya"),
    ],
)
def test_keywords(seeded: Session, description: str, amount: int, expected: str) -> None:
    transaction = _add(seeded, description, amount)
    categorize_transactions(seeded)
    assert _name(seeded, transaction) == expected


def test_every_keyword_rule_points_at_a_seeded_category() -> None:
    seeded_names: dict[CategoryKind, set[str]] = {}
    for kind, seeds in (
        (CategoryKind.EXPENSE, EXPENSE_CATEGORIES),
        (CategoryKind.INCOME, INCOME_CATEGORIES),
        (CategoryKind.TRANSFER, TRANSFER_CATEGORIES),
    ):
        seeded_names[kind] = {seed.name for seed in seeds} | {
            child for seed in seeds for child in seed.children
        }
    seen: set[str] = set()
    for name, kind, words in KEYWORD_RULES:
        assert name in seeded_names[kind], name
        for word in words:
            assert word == " ".join(word.casefold().split()), word
            assert len(word) >= 3, word
            assert word not in seen, word
            seen.add(word)


def test_a_renamed_category_switches_its_keywords_off(seeded: Session) -> None:
    seeded.get_one(Category, _category(seeded, "Jajan & Kopi")).name = "Ngopi"
    seeded.commit()
    transaction = _add(seeded, "KOPI CONTOH")
    categorize_transactions(seeded)
    assert _name(seeded, transaction) == "Lainnya"


# --- which rows a run touches -------------------------------------------------------------


def test_a_category_chosen_by_the_user_is_never_touched(seeded: Session) -> None:
    _rule(seeded, "kopi", "Hiburan")
    mine = _add(seeded, "KOPI CONTOH", category="Kesehatan", by=CategorizedBy.USER)
    for mode in Mode:
        categorize_transactions(seeded, FakeExtractor(), mode=mode)
    assert _name(seeded, mine) == "Kesehatan"
    assert mine.categorized_by == CategorizedBy.USER


def test_pending_leaves_categorized_rows_and_all_redoes_them(seeded: Session) -> None:
    by_ai = _add(seeded, "KOPI CONTOH", category="Hiburan", by=CategorizedBy.AI)
    manual_types = _add(seeded, "SETOR KOPI", kind=TransactionType.SETORAN)

    assert categorize_transactions(seeded).examined == 0
    assert _name(seeded, by_ai) == "Hiburan"

    assert categorize_transactions(seeded, mode=Mode.ALL).examined == 1
    assert _name(seeded, by_ai) == "Jajan & Kopi"
    assert by_ai.categorized_by == CategorizedBy.RULE
    assert _name(seeded, manual_types) is None  # setoran and transfer rows are the user's


def test_fallback_rows_are_tried_again_later(seeded: Session) -> None:
    transaction = _add(seeded, "TOKO SERBA ADA")
    categorize_transactions(seeded)
    assert (_name(seeded, transaction), transaction.categorized_by) == ("Lainnya", None)

    ai = FakeExtractor(suggest={"serba": _category(seeded, "Kebutuhan Rumah")})
    summary = categorize_transactions(seeded, ai)
    assert summary.by_ai == 1
    assert _name(seeded, transaction) == "Kebutuhan Rumah"


def test_user_rules_only_leaves_everything_else_alone(seeded: Session) -> None:
    _rule(seeded, "kopi contoh", "Hiburan")
    match = _add(seeded, "KOPI CONTOH", category="Jajan & Kopi", by=CategorizedBy.RULE)
    untouched = _add(seeded, "INDOMARET")
    ai = FakeExtractor()
    summary = categorize_transactions(seeded, ai, mode=Mode.ALL, user_rules_only=True)
    assert (summary.by_rule, summary.by_keyword, summary.fallback) == (1, 0, 0)
    assert _name(seeded, match) == "Hiburan"
    assert _name(seeded, untouched) is None
    assert ai.batches == []


# --- AI step ------------------------------------------------------------------------------


def test_ai_gets_batches_of_at_most_fifty(seeded: Session) -> None:
    for number in range(MAX_BATCH * 2 + 20):
        seeded.add(
            Transaction(
                date=date(2026, 2, 1),
                type=TransactionType.PENGELUARAN,
                amount=-1000 - number,
                description=f"TOKO SERBA {number}",
                dedup_hash=f"batch-{number}",
            )
        )
    seeded.commit()
    ai = FakeExtractor(suggest={"serba": _category(seeded, "Kebutuhan Rumah")})
    summary = categorize_transactions(seeded, ai)
    assert [len(batch) for batch in ai.batches] == [50, 50, 20]
    assert (summary.by_ai, summary.fallback) == (120, 0)
    # Ids restart in every call: the provider never sees a database id.
    assert [batch[0].id for batch in ai.batches] == [1, 1, 1]


def test_ai_sees_date_amount_and_description_only(seeded: Session) -> None:
    _add(seeded, "TOKO SERBA ADA", -12_500, scope=Scope.BISNIS)
    ai = FakeExtractor()
    categorize_transactions(seeded, ai)
    (item,) = ai.batches[0]
    assert (item.id, item.date, item.amount, item.description) == (
        1,
        date(2026, 2, 1),
        -12_500,
        "TOKO SERBA ADA",
    )
    assert item.__slots__ == ("id", "date", "amount", "description")


def test_an_ai_failure_stops_the_ai_step_but_not_the_run(seeded: Session) -> None:
    for number in range(MAX_BATCH + 5):
        _add(seeded, f"TOKO SERBA {number}")
    keyword = _add(seeded, "KOPI CONTOH")
    ai = FakeExtractor(error=AIError("Tidak bisa terhubung ke AI."))
    summary = categorize_transactions(seeded, ai)
    assert len(ai.batches) == 1  # no second call after the first one failed
    assert summary.ai_error == "Tidak bisa terhubung ke AI."
    assert (summary.by_ai, summary.fallback, summary.by_keyword) == (0, MAX_BATCH + 5, 1)
    assert _name(seeded, keyword) == "Jajan & Kopi"


def test_an_unexpected_ai_error_is_reported_without_its_text(seeded: Session) -> None:
    class Broken(FakeExtractor):
        def categorize(
            self, items: Sequence[AIItem], categories: Sequence[AICategory]
        ) -> list[AISuggestion]:
            raise RuntimeError("TOKO SERBA ADA bocor")

    _add(seeded, "TOKO SERBA ADA")
    summary = categorize_transactions(seeded, Broken())
    assert summary.ai_error is not None
    assert "RuntimeError" in summary.ai_error
    assert "SERBA" not in summary.ai_error
    assert summary.fallback == 1


def test_ai_suggestions_are_checked_again(seeded: Session) -> None:
    income_category = _category(seeded, "Gaji")
    transaction = _add(seeded, "TOKO SERBA ADA")
    business = _add(seeded, "TOKO SERBA USAHA", scope=Scope.BISNIS)

    class Odd(FakeExtractor):
        def categorize(
            self, items: Sequence[AIItem], categories: Sequence[AICategory]
        ) -> list[AISuggestion]:
            return [
                AISuggestion(1, income_category, None, 0.9),  # wrong direction
                AISuggestion(7, income_category, None, 0.9),  # not in the batch
                AISuggestion(2, _category(seeded, "Hiburan"), Scope.KELUARGA, 5.0),
            ]

    summary = categorize_transactions(seeded, Odd())
    assert (summary.by_ai, summary.fallback) == (1, 1)
    assert _name(seeded, transaction) == "Lainnya"
    assert _name(seeded, business) == "Hiburan"
    assert business.confidence == 1.0
    assert business.scope == Scope.BISNIS  # a guessed scope only replaces the default


# --- existing rows and imports ------------------------------------------------------------


def test_backfill_runs_once_and_never_calls_ai(seeded: Session) -> None:
    old = _add(seeded, "KOPI CONTOH")
    summary = backfill_once(seeded)
    assert summary is not None
    assert summary.by_keyword == 1
    assert _name(seeded, old) == "Jajan & Kopi"

    _add(seeded, "KOPI LAGI")
    assert backfill_once(seeded) is None


def test_imported_rows_are_categorized_at_import_time(seeded: Session, settings: Settings) -> None:
    settings.ensure_data_dirs()
    write_text(settings.inbox_dir / "mutasi.csv", SIMPLE_CSV)
    ai = FakeExtractor(suggest={"belanja": _category(seeded, "Kebutuhan Rumah")})
    outcome = imports.import_path(seeded, settings, settings.inbox_dir / "mutasi.csv", ai=ai)
    assert outcome.import_file.row_count == 4

    rows = seeded.scalars(select(Transaction).order_by(Transaction.id)).all()
    names = {row.description: _name(seeded, row) for row in rows}
    assert names == {
        "Gaji Contoh": "Gaji",
        "Kopi Contoh": "Jajan & Kopi",
        "Belanja Contoh": "Kebutuhan Rumah",
        "Parkir Contoh": "Parkir & Tol",
    }
    assert [[item.description for item in batch] for batch in ai.batches] == [["Belanja Contoh"]]


def test_a_categorization_crash_does_not_fail_the_import(
    seeded: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("Kopi Contoh")

    monkeypatch.setattr(imports, "categorize_transactions", boom)
    settings.ensure_data_dirs()
    write_text(settings.inbox_dir / "mutasi.csv", SIMPLE_CSV)
    outcome = imports.import_path(seeded, settings, settings.inbox_dir / "mutasi.csv")
    assert outcome.import_file.status == "processed"
    assert outcome.import_file.row_count == 4


def test_categorization_logs_counts_only(seeded: Session, caplog: pytest.LogCaptureFixture) -> None:
    _add(seeded, "KOPI RAHASIA SEKALI")
    with caplog.at_level("DEBUG"):
        categorize_transactions(seeded, FakeExtractor(error=AIError("x")))
    assert caplog.text
    assert "RAHASIA" not in caplog.text
    assert "kopi" not in caplog.text.casefold()


# --- rule suggestion ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Kopi Contoh", "kopi contoh"),
        ("QR 0212 KOPI  CONTOH 99812", "kopi contoh"),
        ("TRSF E-BANKING DB 1211/FTSCY/WS95031 TOKO MAJU JAYA ABADI", "toko maju jaya abadi"),
        ("12/02 INDOMARET", "indomaret"),
        ("123456 7890", None),
        ("ab", None),
        ("", None),
    ],
)
def test_suggest_rule_pattern(description: str, expected: str | None) -> None:
    assert suggest_rule_pattern(description) == expected
