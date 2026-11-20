"""Schemas for accounts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from bububook.models.enums import AccountType

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
# Long enough for a card number typed with separators; stored masked.
AccountNumber = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]

VISIBLE_DIGITS = 4


def mask_account_number(value: str) -> str:
    """Hide every digit except the last four: `1234-5678-9012` -> `****-****-9012`.

    A number of four digits or fewer would be stored whole that way, so its first digit
    is hidden too (`1234` -> `*234`). A value that already holds a `*` was masked
    before (the stored value sent back by a form) and loses no further digit.
    """
    total_digits = sum(char.isdigit() for char in value)
    at_least = 0 if "*" in value else min(total_digits, 1)
    to_hide = max(total_digits - VISIBLE_DIGITS, at_least)
    masked: list[str] = []
    for char in value:
        if char.isdigit() and to_hide > 0:
            masked.append("*")
            to_hide -= 1
        else:
            masked.append(char)
    return "".join(masked)


def _blank_to_none(value: str | None) -> str | None:
    return value or None


class _AccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("institution", "masked_number", check_fields=False)
    @classmethod
    def _empty_is_none(cls, value: str | None) -> str | None:
        return _blank_to_none(value)

    @field_validator("masked_number", check_fields=False)
    @classmethod
    def _mask(cls, value: str | None) -> str | None:
        # A full number may be typed in; it is never stored or echoed back.
        return mask_account_number(value) if value else None


class AccountCreate(_AccountInput):
    name: Name
    type: AccountType
    institution: OptionalText | None = None
    masked_number: AccountNumber | None = None
    # Multi-currency is out of scope for the MVP; the column exists for later.
    currency: Literal["IDR"] = "IDR"


class AccountUpdate(_AccountInput):
    name: Name | None = None
    type: AccountType | None = None
    institution: OptionalText | None = None
    masked_number: AccountNumber | None = None

    @field_validator("name", "type")
    @classmethod
    def _not_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("tidak boleh kosong")
        return value


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: AccountType
    institution: str | None
    masked_number: str | None
    currency: str
    created_at: datetime
    updated_at: datetime
