from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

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
    MAX_FILE_SIZE_MB: int = 15
    MAX_XLSX_ROWS: int = 5000

    # Comma-separated directories allowed for recursive local folder sync.
    ALLOWED_SCAN_ROOTS: str = "./sample_docs,./data"
    MAX_SCAN_FILES: int = 200

    # Comma-separated extra origins (e.g. https://docs.example.com) allowed to send write requests.
    ALLOWED_ORIGINS: str = ""

    DEFAULT_TOP_K: int = 5
    DEFAULT_ALPHA: float = 0.55

    # Local LLM (Ollama) grounded RAG summarization settings (default: extractive).
    LLM_PROVIDER: str = "extractive"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    OLLAMA_TIMEOUT_SECONDS: float = 30.0
    OLLAMA_HEALTH_TIMEOUT_SECONDS: float = 1.5
    LLM_MAX_HITS: int = 5
    LLM_MAX_CONTEXT_CHARS: int = 4000

    AUTO_SEED_SAMPLE_DOCS: bool = True

    @property
    def upload_path(self) -> Path:
        return Path(self.UPLOAD_DIR)

    @property
    def sample_docs_path(self) -> Path:
        return Path(self.SAMPLE_DOCS_DIR)

    @property
    def max_upload_bytes(self) -> int:
        return min(self.MAX_UPLOAD_SIZE_MB, self.MAX_FILE_SIZE_MB) * 1024 * 1024

    @property
    def max_file_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def allowed_origin_set(self) -> set[str]:
        return {
            origin.strip().rstrip("/").lower()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        }

    @property
    def allowed_scan_root_paths(self) -> list[Path]:
        roots: list[Path] = []
        for entry in self.ALLOWED_SCAN_ROOTS.split(","):
            cleaned = entry.strip()
            if not cleaned:
                continue
            roots.append(Path(cleaned).expanduser().resolve())
        return roots

    @property
    def llm_provider_normalized(self) -> str:
        provider = self.LLM_PROVIDER.strip().lower()
        return provider if provider in {"extractive", "ollama"} else "extractive"

    @property
    def validated_ollama_base_url(self) -> str:
        raw = self.OLLAMA_BASE_URL.strip().rstrip("/")
        parsed = urlsplit(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(
                f"Invalid OLLAMA_BASE_URL ({self.OLLAMA_BASE_URL!r}): must use http or https with a host."
            )
        return raw


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
