"""Runtime settings, read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # "auto" tries the configured LLM and falls back to the rule-based engine.
    provider: str = "auto"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    openai_base_url: str | None = None
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    timeout_seconds: float = 60.0
    database_url: str = "sqlite:///./tcgen.db"

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get
        return cls(
            provider=env("TCGEN_PROVIDER", cls.provider),
            ollama_host=env("OLLAMA_HOST", cls.ollama_host),
            ollama_model=env("OLLAMA_MODEL", cls.ollama_model),
            openai_base_url=env("OPENAI_BASE_URL") or None,
            openai_api_key=env("OPENAI_API_KEY") or None,
            openai_model=env("OPENAI_MODEL", cls.openai_model),
            timeout_seconds=float(env("TCGEN_TIMEOUT", str(cls.timeout_seconds))),
            database_url=env("TCGEN_DATABASE_URL", cls.database_url),
        )
