import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_layout_path() -> Path:
    # services/ai-engine/app/core/config.py -> repo root -> shared/omr_layout_v1.json
    repo_root = Path(__file__).resolve().parents[4]
    candidate = repo_root / "shared" / "omr_layout_v1.json"
    if candidate.exists():
        return candidate
    fallback = repo_root / "omr_layout_v1.json"
    return fallback


def _default_storage_dir() -> Path:
    if os.environ.get("VERCEL"):
        return Path("/tmp/mentoring-storage")
    service_root = Path(__file__).resolve().parents[2]
    return service_root / "storage"


def _default_database_url() -> str:
    if os.environ.get("VERCEL"):
        return "sqlite:////tmp/dev_mentoring.db"
    return "sqlite:///./dev_mentoring.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Sekolah Alam Purwakarta - Mentoring AI Engine"
    DATABASE_URL: str = _default_database_url()
    JWT_SECRET_KEY: str = "change-me-in-production-super-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    STORAGE_DIR: str = str(_default_storage_dir())
    OMR_LAYOUT_PATH: str = str(_default_layout_path())
    LLM_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_ASR_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    GROQ_WHISPER_MODEL: str = "whisper-large-v3-turbo"
    OLLAMA_BASE_URL: str = ""
    OLLAMA_MODEL: str = "qwen2.5:7b-instruct"
    LLM_PROVIDER: str = "auto"
    WHISPER_MODEL_SIZE: str = "small"
    WHISPER_COMPUTE_TYPE: str = "int8"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def storage_path(self) -> Path:
        path = Path(self.STORAGE_DIR)
        if not path.is_absolute():
            service_root = Path(__file__).resolve().parents[2]
            path = (service_root / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        (path / "omr").mkdir(parents=True, exist_ok=True)
        (path / "warped").mkdir(parents=True, exist_ok=True)
        (path / "nlp").mkdir(parents=True, exist_ok=True)
        return path

    @property
    def omr_layout_file(self) -> Path:
        path = Path(self.OMR_LAYOUT_PATH)
        if not path.is_absolute():
            service_root = Path(__file__).resolve().parents[2]
            candidate = (service_root / path).resolve()
            if candidate.exists():
                return candidate
        if path.exists():
            return path
        return _default_layout_path()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


@lru_cache(maxsize=1)
def load_omr_layout() -> dict[str, Any]:
    layout_path = get_settings().omr_layout_file
    with layout_path.open("r", encoding="utf-8") as f:
        return json.load(f)
