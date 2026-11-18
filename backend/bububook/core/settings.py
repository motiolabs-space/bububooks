"""Application settings, read from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/bububook/core/settings.py -> the repo root is three levels above the package.
REPO_ROOT = Path(__file__).resolve().parents[3]

AIProvider = Literal["none", "anthropic", "ollama"]


class Settings(BaseSettings):
    """Runtime configuration. Every value has a safe local default."""

    model_config = SettingsConfigDict(
        env_prefix="BUBU_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    data_dir: Path = Path("./data")
    host: str = "127.0.0.1"
    port: int = Field(default=8787, ge=1, le=65535)
    tips_base_url: str = ""
    ai_provider: AIProvider = "none"
    ai_model: str = ""
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"

    # These two keep their conventional names (no BUBU_ prefix).
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    ollama_base_url: str = Field(
        default="http://localhost:11434", validation_alias="OLLAMA_BASE_URL"
    )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "bububook.db"

    @property
    def inbox_dir(self) -> Path:
        return self.data_dir / "inbox"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def failed_dir(self) -> Path:
        return self.data_dir / "failed"

    def ensure_data_dirs(self) -> None:
        """Create the data folder layout if it does not exist yet."""
        for folder in (self.data_dir, self.inbox_dir, self.processed_dir, self.failed_dir):
            folder.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
