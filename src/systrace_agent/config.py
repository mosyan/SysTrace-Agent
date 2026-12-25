"""Configuration loader for SysTrace-Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    sentry_dsn: str
    sentry_environment: str
    sentry_release: str
    llm_provider: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            sentry_dsn=os.getenv("SENTRY_DSN", "").strip(),
            sentry_environment=os.getenv("SENTRY_ENVIRONMENT", "dev").strip(),
            sentry_release=os.getenv("SENTRY_RELEASE", "systrace-agent@0.1.0").strip(),
            llm_provider=os.getenv("LLM_PROVIDER", "openrouter").strip().lower(),
            llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
            llm_base_url=os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").strip(),
            llm_model=os.getenv("LLM_MODEL", "google/gemini-2.5-flash").strip(),
        )
