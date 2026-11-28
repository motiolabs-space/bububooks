"""Application settings, read from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from bububook.core.db import sqlite_url

# backend/bububook/core/settings.py -> the repo root is three levels above the package.
REPO_ROOT = Path(__file__).resolve().parents[3]

AIProvider = Literal["none", "anthropic", "ollama"]


class Settings(BaseSettings):
    """Runtime configuration. Every value has a safe local default."""

    model_config = SettingsConfigDict(
        env_prefix="BUBU_",
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    data_dir: Path = REPO_ROOT / "data"
    host: str = "127.0.0.1"
    port: int = Field(default=8787, ge=1, le=65535)
    # Extra names the app answers under, comma separated (`buku.example.com`). The local
    # names always work. `*` allows every name: only behind a reverse proxy that checks
    # the Host header itself. See `core/hosts.py`.
    allowed_hosts: str = ""
    tips_base_url: str = ""
    ai_provider: AIProvider = "none"
    ai_model: str = ""
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"
    # Folder with links.json (Tips Keuangan channel shortcuts) and addons.json (Add-on).
    content_dir: Path = REPO_ROOT / "content"
    # Folder with one subfolder per mascot pack (`<name>/manifest.json`).
    mascots_dir: Path = REPO_ROOT / "mascots"
    # Import files dropped into data/inbox or data/rekening while the app runs
    # (BUBU_WATCH_INBOX=false to stop).
    watch_inbox: bool = True

    # These two keep their conventional names (no BUBU_ prefix).
    # A secret: `repr(settings)` and a traceback that prints the settings show stars.
    anthropic_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="ANTHROPIC_API_KEY"
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434", validation_alias="OLLAMA_BASE_URL"
    )

    @field_validator("data_dir", "frontend_dist", "content_dir", "mascots_dir")
    @classmethod
    def _anchor_to_repo_root(cls, value: Path) -> Path:
        """A relative path means "inside the project", whatever the working directory is.

        Otherwise `bububook start` from another folder would silently open a second,
        empty database there.
        """
        return value if value.is_absolute() else REPO_ROOT / value

    @property
    def db_path(self) -> Path:
        return self.data_dir / "bububook.db"

    @property
    def database_url(self) -> URL:
        """The one place that says which database the app opens."""
        return sqlite_url(self.db_path)

    @property
    def inbox_dir(self) -> Path:
        return self.data_dir / "inbox"

    @property
    def statements_dir(self) -> Path:
        """`data/rekening/`: statements the user drops, also in subfolders (one per account).

        Watched like the inbox. It lives inside the data folder so that the Docker
        volume, the backup advice, and the "never commit" rule cover it too.
        """
        return self.data_dir / "rekening"

    @property
    def pending_dir(self) -> Path:
        """Uploads being read, and files that wait for the user to confirm their columns."""
        return self.data_dir / "pending"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def failed_dir(self) -> Path:
        return self.data_dir / "failed"

    def ensure_data_dirs(self) -> None:
        """Create the data folder layout if it does not exist yet."""
        for folder in (
            self.data_dir,
            self.inbox_dir,
            self.statements_dir,
            self.pending_dir,
            self.processed_dir,
            self.failed_dir,
        ):
            folder.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
