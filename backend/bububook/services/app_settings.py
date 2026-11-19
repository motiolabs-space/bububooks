"""User settings kept in the `settings` table (PRD F8).

Only the keys listed here can be read or written through the API; the table also holds
internal flags (seed, import mappings, strategy key maps) that stay private. How the
app is started (AI provider, data folder, port) comes from the environment and is
shown read-only.
"""

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.core.settings import Settings
from bububook.models import Setting
from bububook.schemas.settings import SettingsUpdate
from bububook.services import mascots
from bububook.services.errors import InvalidInputError

KEY_SEDIH_DAYS = "mood.sedih_days"
KEY_MARAH_DAYS = "mood.marah_days"
KEY_DISIPLIN_SEDIH = "mood.disiplin_sedih"
KEY_DISIPLIN_MARAH = "mood.disiplin_marah"
KEY_MASCOT_PACK = "mascot.pack"

# docs/DECISIONS.md section 5 and PRD F6.
INT_DEFAULTS: dict[str, int] = {
    KEY_SEDIH_DAYS: 3,
    KEY_MARAH_DAYS: 7,
    KEY_DISIPLIN_SEDIH: 60,
    KEY_DISIPLIN_MARAH: 40,
}
DEFAULT_MASCOT_PACK = "bubu"


@dataclass(frozen=True, slots=True)
class UserSettings:
    # No record for this many days: Bubu is sedih, then marah.
    sedih_days: int
    marah_days: int
    # Disiplin below this: sedih, then marah.
    disiplin_sedih: int
    disiplin_marah: int
    mascot_pack: str


def _stored(session: Session) -> dict[str, str]:
    keys = [*INT_DEFAULTS, KEY_MASCOT_PACK]
    rows = session.execute(select(Setting.key, Setting.value).where(Setting.key.in_(keys))).all()
    return {row.key: row.value for row in rows}


def _as_int(stored: dict[str, str], key: str) -> int:
    try:
        return int(stored[key])
    except (KeyError, ValueError):
        return INT_DEFAULTS[key]


def read_settings(session: Session) -> UserSettings:
    stored = _stored(session)
    return UserSettings(
        sedih_days=_as_int(stored, KEY_SEDIH_DAYS),
        marah_days=_as_int(stored, KEY_MARAH_DAYS),
        disiplin_sedih=_as_int(stored, KEY_DISIPLIN_SEDIH),
        disiplin_marah=_as_int(stored, KEY_DISIPLIN_MARAH),
        mascot_pack=stored.get(KEY_MASCOT_PACK) or DEFAULT_MASCOT_PACK,
    )


def _put(session: Session, key: str, value: str) -> None:
    row = session.scalars(select(Setting).where(Setting.key == key)).first()
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value


def write_settings(
    session: Session, data: SettingsUpdate, *, mascots_dir: Path | None = None
) -> UserSettings:
    """Change the given settings; everything left out keeps its value.

    With `mascots_dir` the mascot pack must be one that is installed there.
    """
    current = read_settings(session)
    mood = data.mood
    sedih_days = current.sedih_days
    marah_days = current.marah_days
    disiplin_sedih = current.disiplin_sedih
    disiplin_marah = current.disiplin_marah
    if mood is not None:
        sedih_days = mood.sedih_days if mood.sedih_days is not None else sedih_days
        marah_days = mood.marah_days if mood.marah_days is not None else marah_days
        if mood.disiplin_sedih is not None:
            disiplin_sedih = mood.disiplin_sedih
        if mood.disiplin_marah is not None:
            disiplin_marah = mood.disiplin_marah
    if sedih_days >= marah_days:
        raise InvalidInputError("Batas hari untuk marah harus lebih besar dari batas hari sedih.")
    if disiplin_marah >= disiplin_sedih:
        raise InvalidInputError("Batas Disiplin untuk marah harus lebih kecil dari batas sedih.")
    if (
        data.mascot_pack is not None
        and mascots_dir is not None
        and mascots.load_pack(mascots_dir, data.mascot_pack) is None
    ):
        raise InvalidInputError("Paket maskot ini belum terpasang atau tidak lengkap.")
    _put(session, KEY_SEDIH_DAYS, str(sedih_days))
    _put(session, KEY_MARAH_DAYS, str(marah_days))
    _put(session, KEY_DISIPLIN_SEDIH, str(disiplin_sedih))
    _put(session, KEY_DISIPLIN_MARAH, str(disiplin_marah))
    if data.mascot_pack is not None:
        _put(session, KEY_MASCOT_PACK, data.mascot_pack)
    session.commit()
    return read_settings(session)


def ai_is_ready(settings: Settings) -> bool:
    return settings.ai_provider != "none" and bool(settings.ai_model)
