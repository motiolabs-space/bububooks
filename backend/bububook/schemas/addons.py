"""Schema of the Add-on catalog."""

from typing import Literal

from pydantic import BaseModel


class AddonRead(BaseModel):
    key: str
    group: str
    status: Literal["available", "link", "soon"]
    # Internal page of an `available` entry.
    route: str | None
    # Outside address of a `link` entry, else empty.
    url: str
    partner: str
    note: str
