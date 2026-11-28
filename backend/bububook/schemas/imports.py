"""Schemas for the import pipeline."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, computed_field

from bububook.models.enums import ImportStatus
from bububook.parsers.generic_csv import ColumnMapping

# Ids are 32-bit integers on PostgreSQL; a larger number can never match a row.
DbId = Annotated[int, Field(ge=1, le=2_147_483_647)]


class ImportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    source_type: str
    status: ImportStatus
    error: str | None
    # Transactions added by this file, and rows skipped because they already existed.
    row_count: int
    duplicate_count: int
    account_id: int | None
    # True when the rows were read by AI and should be checked by the user.
    needs_review: bool
    created_at: datetime
    updated_at: datetime
    # Internal detail (proposal, confidence, source signature); summarized below.
    mapping: dict[str, Any] | None = Field(default=None, exclude=True)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def needs_mapping(self) -> bool:
        """True while the file waits for the user to confirm its columns."""
        return self.status == ImportStatus.PENDING

    @computed_field  # type: ignore[prop-decorator]
    @property
    def confidence(self) -> float | None:
        if not self.mapping:
            return None
        value = self.mapping.get("confidence")
        return float(value) if isinstance(value, int | float) else None

    def _count(self, key: str) -> int:
        value = (self.mapping or {}).get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    @computed_field  # type: ignore[prop-decorator]
    @property
    def skipped_count(self) -> int:
        """Data rows left out because their date or amount could not be read."""
        return self._count("skipped_rows")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def skipped_date_count(self) -> int:
        """The part of `skipped_count` whose date could not be read (0 when not known)."""
        return self._count("skipped_date_rows")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def skipped_amount_count(self) -> int:
        """The part of `skipped_count` with a date but no amount (0 when not known)."""
        return self._count("skipped_amount_rows")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def future_count(self) -> int:
        """Rows left out because their date is more than a year after the import day."""
        return self._count("future_rows")


class ImportUploadResult(ImportRead):
    # True when exactly this file was imported before; nothing was added.
    duplicate: bool = False


class MappingPreviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    import_id: int
    # Column names in file order; `ColumnMapping` refers to them by position (from 0).
    columns: list[str]
    # The first few data rows, as text.
    rows: list[list[str]]
    # The guess to start from. None when no usable guess was found.
    mapping: ColumnMapping | None
    confidence: float
    # True when the date column holds dates in two orders (13/01 and 01/14): whichever
    # order is confirmed, the rows written the other way are left out.
    mixed_date_order: bool = False


class MappingConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mapping: ColumnMapping
    account_id: DbId | None = None
    # Use the same columns (and account) for later files with the same header.
    remember: bool = True
