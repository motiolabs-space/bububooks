"""Run Alembic migrations from inside the app (no alembic.ini needed)."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine

from bububook.core.settings import REPO_ROOT

ALEMBIC_DIR = REPO_ROOT / "backend" / "alembic"


def alembic_config() -> Config:
    config = Config()
    # Config values go through ConfigParser interpolation, so a literal % is doubled.
    config.set_main_option("script_location", str(ALEMBIC_DIR).replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    return config


def upgrade_database(engine: Engine, revision: str = "head") -> None:
    """Bring the database to `revision`. Safe to call on every start."""
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def downgrade_database(engine: Engine, revision: str) -> None:
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, revision)
