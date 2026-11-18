"""initial schema

Revision ID: 0001
Revises: none
Create Date: 2026-11-19 01:08:08.523260
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "bank",
                "credit_card",
                "ewallet",
                "marketplace",
                "cash",
                name="accounttype",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("institution", sa.String(length=120), nullable=True),
        sa.Column("masked_number", sa.String(length=40), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_accounts")),
    )
    op.create_table(
        "allocation_strategies",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("template_key", sa.String(length=40), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_modified", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_allocation_strategies")),
    )
    with op.batch_alter_table("allocation_strategies", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_allocation_strategies_effective_from"), ["effective_from"], unique=False
        )

    op.create_table(
        "categories",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "expense", "income", "transfer", name="categorykind", native_enum=False, length=32
            ),
            nullable=False,
        ),
        sa.Column("fund_key", sa.String(length=40), nullable=True),
        sa.Column("icon", sa.String(length=16), nullable=True),
        sa.Column("color", sa.String(length=9), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["categories.id"], name=op.f("fk_categories_parent_id_categories")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
    )
    with op.batch_alter_table("categories", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_categories_parent_id"), ["parent_id"], unique=False)

    op.create_table(
        "daily_checkins",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "recorded", "no_transaction_today", name="checkinkind", native_enum=False, length=32
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_daily_checkins")),
        sa.UniqueConstraint("date", name=op.f("uq_daily_checkins_date")),
    )
    op.create_table(
        "import_files",
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=60), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending", "processed", "failed", name="importstatus", native_enum=False, length=32
            ),
            nullable=False,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_files")),
        sa.UniqueConstraint("sha256", name=op.f("uq_import_files_sha256")),
    )
    op.create_table(
        "income_reminders",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("main", "second_income", name="reminderkind", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column(
            "cadence",
            sa.Enum(
                "daily", "weekly", "monthly", "yearly", name="cadence", native_enum=False, length=32
            ),
            nullable=False,
        ),
        sa.Column("expected_amount", sa.BigInteger(), nullable=False),
        sa.Column("next_due", sa.Date(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_income_reminders")),
    )
    with op.batch_alter_table("income_reminders", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_income_reminders_next_due"), ["next_due"], unique=False
        )

    op.create_table(
        "life_plans",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("target_amount", sa.BigInteger(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("saved_amount", sa.BigInteger(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "achieved",
                "archived",
                name="lifeplanstatus",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("fund_key", sa.String(length=40), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_life_plans")),
    )
    op.create_table(
        "mood_snapshots",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "mood",
            sa.Enum("senang", "sedih", "marah", name="mood", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("kenyang", sa.Integer(), nullable=False),
        sa.Column("disiplin", sa.Integer(), nullable=False),
        sa.Column("streak", sa.Integer(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mood_snapshots")),
    )
    with op.batch_alter_table("mood_snapshots", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mood_snapshots_date"), ["date"], unique=False)

    op.create_table(
        "settings",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_settings")),
        sa.UniqueConstraint("key", name=op.f("uq_settings_key")),
    )
    op.create_table(
        "funds",
        sa.Column("strategy_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("percent", sa.Integer(), nullable=False),
        sa.Column("color", sa.String(length=9), nullable=True),
        sa.Column("icon", sa.String(length=16), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("carry_over", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["strategy_id"],
            ["allocation_strategies.id"],
            name=op.f("fk_funds_strategy_id_allocation_strategies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_funds")),
        sa.UniqueConstraint("strategy_id", "key", name=op.f("uq_funds_strategy_id")),
    )
    with op.batch_alter_table("funds", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_funds_strategy_id"), ["strategy_id"], unique=False)

    op.create_table(
        "rules",
        sa.Column("pattern", sa.String(length=255), nullable=False),
        sa.Column("is_regex", sa.Boolean(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column(
            "scope",
            sa.Enum("bisnis", "pribadi", "keluarga", name="scope", native_enum=False, length=32),
            nullable=True,
        ),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"], name=op.f("fk_rules_category_id_categories")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rules")),
    )
    with op.batch_alter_table("rules", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_rules_category_id"), ["category_id"], unique=False)

    op.create_table(
        "transactions",
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("import_file_id", sa.Integer(), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "pemasukan",
                "pengeluaran",
                "setoran",
                "transfer",
                name="transactiontype",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("fund_id", sa.Integer(), nullable=True),
        sa.Column("life_plan_id", sa.Integer(), nullable=True),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("merchant", sa.String(length=160), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column(
            "scope",
            sa.Enum("bisnis", "pribadi", "keluarga", name="scope", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("is_emergency", sa.Boolean(), nullable=False),
        sa.Column(
            "categorized_by",
            sa.Enum("rule", "ai", "user", name="categorizedby", native_enum=False, length=32),
            nullable=True,
        ),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("dedup_hash", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"], ["accounts.id"], name=op.f("fk_transactions_account_id_accounts")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"], name=op.f("fk_transactions_category_id_categories")
        ),
        sa.ForeignKeyConstraint(
            ["fund_id"], ["funds.id"], name=op.f("fk_transactions_fund_id_funds")
        ),
        sa.ForeignKeyConstraint(
            ["import_file_id"],
            ["import_files.id"],
            name=op.f("fk_transactions_import_file_id_import_files"),
        ),
        sa.ForeignKeyConstraint(
            ["life_plan_id"],
            ["life_plans.id"],
            name=op.f("fk_transactions_life_plan_id_life_plans"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transactions")),
        sa.UniqueConstraint("dedup_hash", name=op.f("uq_transactions_dedup_hash")),
    )
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_transactions_account_id"), ["account_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_transactions_category_id"), ["category_id"], unique=False
        )
        batch_op.create_index("ix_transactions_date_type", ["date", "type"], unique=False)
        batch_op.create_index("ix_transactions_fund_id_date", ["fund_id", "date"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_transactions_import_file_id"), ["import_file_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_transactions_life_plan_id"), ["life_plan_id"], unique=False
        )

    op.create_table(
        "income_allocations",
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("fund_key", sa.String(length=40), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("is_override", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["transactions.id"],
            name=op.f("fk_income_allocations_transaction_id_transactions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_income_allocations")),
        sa.UniqueConstraint(
            "transaction_id", "fund_key", name=op.f("uq_income_allocations_transaction_id")
        ),
    )
    with op.batch_alter_table("income_allocations", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_income_allocations_fund_key"), ["fund_key"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_income_allocations_transaction_id"), ["transaction_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("income_allocations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_income_allocations_transaction_id"))
        batch_op.drop_index(batch_op.f("ix_income_allocations_fund_key"))

    op.drop_table("income_allocations")
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_transactions_life_plan_id"))
        batch_op.drop_index(batch_op.f("ix_transactions_import_file_id"))
        batch_op.drop_index("ix_transactions_fund_id_date")
        batch_op.drop_index("ix_transactions_date_type")
        batch_op.drop_index(batch_op.f("ix_transactions_category_id"))
        batch_op.drop_index(batch_op.f("ix_transactions_account_id"))

    op.drop_table("transactions")
    with op.batch_alter_table("rules", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_rules_category_id"))

    op.drop_table("rules")
    with op.batch_alter_table("funds", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_funds_strategy_id"))

    op.drop_table("funds")
    op.drop_table("settings")
    with op.batch_alter_table("mood_snapshots", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mood_snapshots_date"))

    op.drop_table("mood_snapshots")
    op.drop_table("life_plans")
    with op.batch_alter_table("income_reminders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_income_reminders_next_due"))

    op.drop_table("income_reminders")
    op.drop_table("import_files")
    op.drop_table("daily_checkins")
    with op.batch_alter_table("categories", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_categories_parent_id"))

    op.drop_table("categories")
    with op.batch_alter_table("allocation_strategies", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_allocation_strategies_effective_from"))

    op.drop_table("allocation_strategies")
    op.drop_table("accounts")
