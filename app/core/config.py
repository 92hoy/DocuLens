from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "DocuLens"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    DATABASE_URL: str = "sqlite:///./data/doculens.db"
    UPLOAD_DIR: str = "data/uploads"
    SAMPLE_DOCS_DIR: str = "sample_docs"

    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 100
    MAX_UPLOAD_SIZE_MB: int = 15
    MAX_XLSX_ROWS: int = 5000

    DEFAULT_TOP_K: int = 5
    DEFAULT_ALPHA: float = 0.55

    AUTO_SEED_SAMPLE_DOCS: bool = True

    @property
    def upload_path(self) -> Path:
        return Path(self.UPLOAD_DIR)

    @property
    def sample_docs_path(self) -> Path:
        return Path(self.SAMPLE_DOCS_DIR)

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
