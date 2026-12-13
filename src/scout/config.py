"""Runtime settings, loaded from `.env` (see `.env.example`)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def split_model(spec: str, default_provider: str) -> tuple[str, str]:
    """'provider:model-id' -> ('provider', 'model-id'); a bare id uses LLM_PROVIDER."""
    provider, _, model = spec.strip().rpartition(":")
    return provider or default_provider, model


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    # --- LLM ---
    llm_provider: str = "google_genai"
    llm_model: str = "gemini-3.6-flash"
    llm_fallback_model: str = ""
    google_api_key: SecretStr = SecretStr("")  # one or more, comma-separated: each is a separate free quota
    anthropic_api_key: SecretStr = SecretStr("")  # for the paid provider's models (see .env.example)
    llm_requests_per_minute: float = 12.0  # client-side throttle; keeps us under free-tier quotas
    llm_cache: bool = False  # development only: answer repeated identical prompts from .cache/llm.sqlite

    # --- Jobs API (Adzuna) ---
    adzuna_app_id: SecretStr = SecretStr("")
    adzuna_app_key: SecretStr = SecretStr("")
    adzuna_cache_ttl_hours: float = 24.0  # 0 disables the on-disk cache

    # --- Agent behaviour ---
    max_clarify_rounds: int = 2  # pause at most this many times before proceeding on stated assumptions
    max_fetch_retries: int = 2  # "broaden and fetch again, at most twice"
    max_runs_per_day: int = 30  # new runs a day on the web server (0 = no limit): visitors can't drain the free quota
    min_relevant_postings: int = 30  # below this, evidence is too thin -> broaden the search

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # The project's .env wins over OS environment variables, so a stale machine-wide
        # GOOGLE_API_KEY can't silently shadow the key configured for this project.
        # Deployments have no .env file, so they fall through to real environment variables.
        return init_settings, dotenv_settings, env_settings, file_secret_settings

    def models(self) -> list[str]:
        """The model chain in order: LLM_MODEL, then each LLM_FALLBACK_MODEL (comma-separated)."""
        return [self.llm_model, *(m.strip() for m in self.llm_fallback_model.split(",") if m.strip())]

    def missing_credentials(self) -> list[str]:
        missing = []
        providers = {split_model(m, self.llm_provider)[0] for m in self.models()}
        if "google_genai" in providers and not self.google_api_key.get_secret_value():
            missing.append("GOOGLE_API_KEY")
        if "anthropic" in providers and not self.anthropic_api_key.get_secret_value():
            missing.append("ANTHROPIC_API_KEY")
        if not self.adzuna_app_id.get_secret_value():
            missing.append("ADZUNA_APP_ID")
        if not self.adzuna_app_key.get_secret_value():
            missing.append("ADZUNA_APP_KEY")
        return missing


@lru_cache
def get_settings() -> Settings:
    return Settings()
