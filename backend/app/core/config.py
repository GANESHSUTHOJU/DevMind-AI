from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "DevMind AI"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    ENCRYPTION_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Database & Redis
    DATABASE_URL: str = "sqlite:///./data/devmind.db"
    REDIS_URL: str = ""

    # Storage
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    PROJECTS_STORAGE_DIR: str = "./data/workspaces"
    UPLOADS_DIR: str = "./data/uploads"
    MAX_UPLOAD_SIZE_MB: int = 50

    # Auth & Cookies
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20

    # AI Providers (configurable, never hardcoded obsolete models)
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    DEFAULT_FAST_MODEL: str = "gemini:gemini-3-flash-preview"
    DEFAULT_BALANCED_MODEL: str = "gemini:gemini-3-flash-preview"
    DEFAULT_DEEP_MODEL: str = "anthropic:claude-sonnet-4-20250514"
    DEFAULT_LOCAL_MODEL: str = "ollama:qwen2.5-coder:7b"
    DEFAULT_EMBEDDING_MODEL: str = "local:tfidf-hash-384"

    # Execution Sandbox
    EXECUTION_MODE: str = "docker"
    EXECUTION_WORKER_URL: str = "http://localhost:8090"
    EXECUTION_WORKER_TOKEN: str = "devmind-internal-worker-token"
    SANDBOX_CPU_LIMIT: float = 1.0
    SANDBOX_MEMORY_LIMIT: str = "512m"
    SANDBOX_PIDS_LIMIT: int = 64
    SANDBOX_TIMEOUT_SECONDS: int = 60
    SANDBOX_NETWORK_MODE: str = "none"

    # GitHub OAuth
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:5173/github/callback"

    # Budgets & Limits
    DEFAULT_MAX_TOKENS_PER_WORKFLOW: int = 250000
    DEFAULT_MAX_COST_USD_PER_WORKFLOW: float = 5.0
    DEFAULT_MAX_REPAIR_ATTEMPTS: int = 3
    DEFAULT_MAX_RECURSION_LIMIT: int = 35

    # Telemetry
    OTEL_ENABLED: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    LOG_LEVEL: str = "INFO"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    def ensure_directories(self) -> None:
        for d in [self.CHROMA_PERSIST_DIR, self.PROJECTS_STORAGE_DIR, self.UPLOADS_DIR, "./data"]:
            Path(d).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
