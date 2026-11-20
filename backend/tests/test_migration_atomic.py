"""A migration that stops half way leaves the database as it was (review finding P1-L3)."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import main as alembic_main
from sqlalchemy import Engine, inspect, text

from bububook.core import migrations
from bububook.core.db import make_engine, make_session_factory, sqlite_url
from bububook.core.migrations import ALEMBIC_DIR, downgrade_database, upgrade_database
from bububook.core.settings import REPO_ROOT, get_settings
from bububook.models import Account, AllocationStrategy, Fund, Transaction
from bububook.models.enums import AccountType, TransactionType
from bububook.services.seed import seed_database

REAL_HEAD = "0006"

BROKEN_REVISION = '''"""a migration that fails after its first statements"""

import sqlalchemy as sa
from alembic import op

revision = "9999"
down_revision = "{head}"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("setengah_jadi", sa.Column("id", sa.Integer(), primary_key=True))
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.add_column(sa.Column("setengah", sa.String(length=10), nullable=True))
    op.execute("INSERT INTO settings (key, value, created_at, updated_at) "
               "VALUES ('setengah', 'x', '2026-01-01 00:00:00', '2026-01-01 00:00:00')")
    raise RuntimeError("stopped half way")


def downgrade() -> None:
    op.drop_table("setengah_jadi")
'''


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    db_engine = make_engine(sqlite_url(tmp_path / "test.db"))
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def broken_chain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A copy of the real migrations plus one revision that raises in the middle."""
    folder = tmp_path / "alembic copy"
    shutil.copytree(ALEMBIC_DIR, folder, ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "versions" / "20990101_9999_broken.py").write_text(
        BROKEN_REVISION.format(head=REAL_HEAD), encoding="utf-8"
    )
    monkeypatch.setattr(migrations, "ALEMBIC_DIR", folder)
    return folder


def _schema(engine: Engine) -> dict[str, list[str]]:
    inspector = inspect(engine)
    return {
        table: sorted(column["name"] for column in inspector.get_columns(table))
        for table in sorted(inspector.get_table_names())
    }


def _revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        if not inspect(connection).has_table("alembic_version"):
            return None
        return connection.execute(text("SELECT version_num FROM alembic_version")).scalar()


def test_the_real_head_is_the_one_this_file_names(engine: Engine) -> None:
    upgrade_database(engine)
    assert _revision(engine) == REAL_HEAD


def test_a_failed_migration_leaves_an_existing_database_as_it_was(
    engine: Engine, broken_chain: Path
) -> None:
    upgrade_database(engine, REAL_HEAD)
    with make_session_factory(engine)() as session:
        seed_database(session)
    before = _schema(engine)

    with pytest.raises(RuntimeError, match="stopped half way"):
        upgrade_database(engine)

    assert _schema(engine) == before
    assert "setengah_jadi" not in before
    assert _revision(engine) == REAL_HEAD
    with engine.connect() as connection:
        left = connection.execute(text("SELECT count(*) FROM settings WHERE key = 'setengah'"))
        assert left.scalar() == 0
        # Foreign keys are checked again on the connection the migration used.
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    # The same start again fails the same way, not with "table already exists".
    with pytest.raises(RuntimeError, match="stopped half way"):
        upgrade_database(engine)
    assert _schema(engine) == before


def test_a_failed_migration_on_a_new_database_leaves_no_table_at_all(
    engine: Engine, broken_chain: Path
) -> None:
    with pytest.raises(RuntimeError, match="stopped half way"):
        upgrade_database(engine)
    assert _schema(engine) == {}

    # With the broken revision gone, the same file migrates cleanly.
    (broken_chain / "versions" / "20990101_9999_broken.py").unlink()
    upgrade_database(engine)
    assert _revision(engine) == REAL_HEAD
    assert "setengah_jadi" not in _schema(engine)


def test_the_alembic_command_line_is_atomic_too(
    tmp_path: Path, broken_chain: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "cli data"
    monkeypatch.setenv("BUBU_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    ini = tmp_path / "alembic.ini"
    ini.write_text(
        (REPO_ROOT / "alembic.ini")
        .read_text(encoding="utf-8")
        .replace("%(here)s/backend/alembic", broken_chain.as_posix().replace("%", "%%")),
        encoding="utf-8",
    )
    try:
        with pytest.raises(RuntimeError, match="stopped half way"):
            alembic_main(["-c", str(ini), "upgrade", "head"])
    finally:
        get_settings.cache_clear()
    engine = make_engine(sqlite_url(data_dir / "bububook.db"))
    try:
        assert _schema(engine) == {}
    finally:
        engine.dispose()


def test_rebuilding_a_table_keeps_the_rows_that_point_at_it(engine: Engine) -> None:
    """0006 rebuilds `funds`; the fund of every transaction must survive it both ways."""
    upgrade_database(engine, "0005")
    with make_session_factory(engine)() as session:
        seed_database(session)
        fund = session.query(Fund).order_by(Fund.id).first()
        assert fund is not None
        account = Account(name="Dompet", type=AccountType.CASH)
        session.add(account)
        session.flush()
        import datetime as dt

        session.add(
            Transaction(
                date=dt.date(2026, 1, 5),
                type=TransactionType.PENGELUARAN,
                amount=-25_000,
                description="Kopi Contoh",
                account_id=account.id,
                fund_id=fund.id,
                dedup_hash="abc",
            )
        )
        session.commit()
        fund_id = fund.id
        strategies = session.query(AllocationStrategy).count()
        funds = session.query(Fund).count()

    def check() -> None:
        with make_session_factory(engine)() as session:
            assert session.query(Transaction).one().fund_id == fund_id
            assert session.query(Fund).count() == funds
            assert session.query(AllocationStrategy).count() == strategies
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1

    upgrade_database(engine)
    check()
    downgrade_database(engine, "0005")
    check()
    upgrade_database(engine)
    check()
