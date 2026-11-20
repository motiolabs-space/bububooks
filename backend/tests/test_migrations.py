"""The Alembic migration builds the full schema on a fresh database."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import main as alembic_main
from alembic.migration import MigrationContext
from sqlalchemy import CheckConstraint, Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from bububook.core.db import make_engine, sqlite_url
from bububook.core.migrations import downgrade_database, upgrade_database
from bububook.core.settings import REPO_ROOT, get_settings
from bububook.models import Base

EXPECTED_TABLES = {
    "accounts",
    "import_files",
    "transactions",
    "categories",
    "rules",
    "allocation_strategies",
    "funds",
    "income_allocations",
    "daily_checkins",
    "life_plans",
    "income_reminders",
    "mood_snapshots",
    "settings",
}


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """The real thing: a new SQLite file that the migrations build from nothing.

    The shared `engine` fixture hands out copies of a template; here the migration
    itself is under test, so every test runs it.
    """
    folder = tmp_path / "db folder"
    folder.mkdir()
    db_engine = make_engine(sqlite_url(folder / "test.db"))
    upgrade_database(db_engine)
    yield db_engine
    db_engine.dispose()


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_models_cover_the_data_model() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_upgrade_creates_every_table_on_a_fresh_database(engine: Engine) -> None:
    assert _tables(engine) == EXPECTED_TABLES


def test_every_table_has_id_and_timestamps(engine: Engine) -> None:
    inspector = inspect(engine)
    for table in EXPECTED_TABLES:
        columns = {column["name"] for column in inspector.get_columns(table)}
        assert {"id", "created_at", "updated_at"} <= columns, table


def test_migration_matches_the_models(engine: Engine) -> None:
    """No drift: autogenerate finds nothing to add after the migration ran."""
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []


def test_upgrade_is_safe_to_repeat(engine: Engine) -> None:
    upgrade_database(engine)
    assert _tables(engine) == EXPECTED_TABLES


def test_downgrade_removes_everything_and_upgrade_restores_it(engine: Engine) -> None:
    downgrade_database(engine, "base")
    assert _tables(engine) == set()
    upgrade_database(engine)
    assert _tables(engine) == EXPECTED_TABLES


def test_unique_constraints_exist(engine: Engine) -> None:
    inspector = inspect(engine)

    def unique_columns(table: str) -> set[tuple[str, ...]]:
        return {
            tuple(constraint["column_names"])
            for constraint in inspector.get_unique_constraints(table)
        }

    assert ("sha256",) in unique_columns("import_files")
    assert ("dedup_hash",) in unique_columns("transactions")
    assert ("date",) in unique_columns("daily_checkins")
    assert ("key",) in unique_columns("settings")
    assert ("strategy_id", "key") in unique_columns("funds")
    assert ("transaction_id", "fund_key") in unique_columns("income_allocations")


def test_the_emergency_index_comes_and_goes_with_its_migration(engine: Engine) -> None:
    def indexes() -> dict[str, list[str | None]]:
        return {
            index["name"] or "": list(index["column_names"])
            for index in inspect(engine).get_indexes("transactions")
        }

    assert indexes()["ix_transactions_is_emergency_date"] == ["is_emergency", "date"]
    downgrade_database(engine, "0004")
    assert "ix_transactions_is_emergency_date" not in indexes()
    assert "ix_transactions_type_date" in indexes()
    upgrade_database(engine)
    assert indexes()["ix_transactions_is_emergency_date"] == ["is_emergency", "date"]


def test_database_file_is_created_inside_the_given_folder(tmp_path: Path) -> None:
    db_path = tmp_path / "another folder" / "bububook.db"
    db_path.parent.mkdir()
    engine = make_engine(sqlite_url(db_path))
    try:
        upgrade_database(engine)
    finally:
        engine.dispose()
    assert db_path.is_file()


def test_alembic_command_line_upgrades_the_configured_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`alembic upgrade head` from the repo root uses BUBU_DATA_DIR, not a URL in the ini file."""
    data_dir = tmp_path / "cli data"
    monkeypatch.setenv("BUBU_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    try:
        alembic_main(["-c", str(REPO_ROOT / "alembic.ini"), "upgrade", "head"])
    finally:
        get_settings.cache_clear()

    engine = make_engine(sqlite_url(data_dir / "bububook.db"))
    try:
        assert _tables(engine) == EXPECTED_TABLES
    finally:
        engine.dispose()


def test_0002_keeps_existing_import_rows_and_can_be_undone(tmp_path: Path) -> None:
    """Rows written before the import pipeline columns existed get the defaults."""
    engine = make_engine(sqlite_url(tmp_path / "old.db"))
    try:
        upgrade_database(engine, "0001")
        old_columns = {column["name"] for column in inspect(engine).get_columns("import_files")}
        assert "stored_name" not in old_columns
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO import_files "
                    "(filename, sha256, source_type, status, row_count, created_at, updated_at) "
                    "VALUES ('lama.csv', 'abc', 'generic_csv', 'processed', 3, "
                    "'2026-01-01 00:00:00', '2026-01-01 00:00:00')"
                )
            )
        upgrade_database(engine)
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT row_count, duplicate_count, needs_review, account_id, mapping "
                    "FROM import_files"
                )
            ).one()
        assert (row[0], row[1], bool(row[2]), row[3], row[4]) == (3, 0, False, None, None)

        downgrade_database(engine, "0001")
        assert {
            column["name"] for column in inspect(engine).get_columns("import_files")
        } == old_columns
    finally:
        engine.dispose()


def test_0003_adds_the_scope_lock_unset_and_can_be_undone(tmp_path: Path) -> None:
    """Rows from before the column existed have no hand-set scope."""
    engine = make_engine(sqlite_url(tmp_path / "old.db"))
    try:
        upgrade_database(engine, "0002")
        old_columns = {column["name"] for column in inspect(engine).get_columns("transactions")}
        assert "scope_set_by_user" not in old_columns
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO transactions "
                    "(date, type, amount, description, scope, is_emergency, dedup_hash, "
                    "created_at, updated_at) "
                    "VALUES ('2026-01-01', 'pengeluaran', -25000, 'Kopi Contoh', 'keluarga', 0, "
                    "'abc', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
                )
            )
        upgrade_database(engine)
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT scope, scope_set_by_user, amount FROM transactions")
            ).one()
        assert (row[0], bool(row[1]), row[2]) == ("keluarga", False, -25000)

        downgrade_database(engine, "0002")
        assert {
            column["name"] for column in inspect(engine).get_columns("transactions")
        } == old_columns
    finally:
        engine.dispose()


# --- 0006: range checks (review finding P1-L5) ------------------------------------------------


def _insert_fund(engine: Engine, percent: int, key: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO funds (strategy_id, key, name, percent, sort_order, carry_over, "
                "created_at, updated_at) VALUES (1, :key, 'Pos', :percent, 0, 1, "
                "'2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            ),
            {"key": key, "percent": percent},
        )


def _insert_snapshot(engine: Engine, kenyang: int, disiplin: int) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO mood_snapshots (date, mood, kenyang, disiplin, streak, reasons, "
                "created_at, updated_at) VALUES ('2026-01-01', 'senang', :kenyang, :disiplin, "
                "0, '[]', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            ),
            {"kenyang": kenyang, "disiplin": disiplin},
        )


def _insert_strategy(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO allocation_strategies (id, name, effective_from, is_active, "
                "is_modified, created_at, updated_at) VALUES (1, 'Uji', '2026-01-01', 1, 0, "
                "'2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )


def test_the_database_refuses_a_percent_or_a_meter_out_of_range(engine: Engine) -> None:
    _insert_strategy(engine)
    _insert_fund(engine, 0, "nol")
    _insert_fund(engine, 10000, "penuh")
    for percent, key in ((-1, "kurang"), (10001, "lebih")):
        with pytest.raises(IntegrityError, match="CHECK constraint"):
            _insert_fund(engine, percent, key)
    _insert_snapshot(engine, 0, 100)
    for kenyang, disiplin in ((-1, 50), (101, 50), (50, -1), (50, 101)):
        with pytest.raises(IntegrityError, match="CHECK constraint"):
            _insert_snapshot(engine, kenyang, disiplin)


def test_0006_clamps_old_rows_keeps_the_rest_and_can_be_undone(tmp_path: Path) -> None:
    engine = make_engine(sqlite_url(tmp_path / "old.db"))
    try:
        upgrade_database(engine, "0005")
        _insert_strategy(engine)
        for percent, key in ((-5, "kurang"), (2500, "biasa"), (12000, "lebih")):
            _insert_fund(engine, percent, key)
        _insert_snapshot(engine, 130, -4)
        before = {column["name"] for column in inspect(engine).get_columns("funds")}

        upgrade_database(engine)
        with engine.connect() as connection:
            funds = connection.execute(text("SELECT key, percent FROM funds ORDER BY key")).all()
            meters = connection.execute(text("SELECT kenyang, disiplin FROM mood_snapshots")).one()
        assert [tuple(row) for row in funds] == [("biasa", 2500), ("kurang", 0), ("lebih", 10000)]
        assert tuple(meters) == (100, 0)
        assert {column["name"] for column in inspect(engine).get_columns("funds")} == before
        names = {check["name"] for check in inspect(engine).get_check_constraints("funds")}
        assert names == {"ck_funds_percent_range"}
        snapshot_checks = inspect(engine).get_check_constraints("mood_snapshots")
        assert {check["name"] for check in snapshot_checks} == {
            "ck_mood_snapshots_kenyang_range",
            "ck_mood_snapshots_disiplin_range",
        }
        # The unique pair and the index of the rebuilt table are still there.
        uniques = inspect(engine).get_unique_constraints("funds")
        assert [tuple(item["column_names"]) for item in uniques] == [("strategy_id", "key")]
        assert [index["name"] for index in inspect(engine).get_indexes("funds")] == [
            "ix_funds_strategy_id"
        ]

        downgrade_database(engine, "0005")
        assert inspect(engine).get_check_constraints("funds") == []
        assert inspect(engine).get_check_constraints("mood_snapshots") == []
        _insert_fund(engine, 10001, "boleh lagi")
    finally:
        engine.dispose()


def test_the_models_name_the_same_checks_as_the_migration(engine: Engine) -> None:
    """Autogenerate does not compare CHECK constraints, so this test does."""
    inspector = inspect(engine)
    for table in ("funds", "mood_snapshots"):
        in_models = {
            str(constraint.name): str(constraint.sqltext)
            for constraint in Base.metadata.tables[table].constraints
            if isinstance(constraint, CheckConstraint)
        }
        in_database = {
            str(check["name"]): check["sqltext"] for check in inspector.get_check_constraints(table)
        }
        assert in_models == in_database, table
