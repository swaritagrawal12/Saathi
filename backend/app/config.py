from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_env: str = "development"
    log_level: str = "INFO"

    llm_provider: str = "gemini"
    llm_model_live: str = "gemini-3.5-flash-lite"
    llm_model_extractor: str = "gemini-3.5-flash-lite"

    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    stt_provider: str = "whisper_local"
    stt_model: str = "small"
    tts_provider: str = "edge"
    tts_model: str = "edge-tts"
    tts_voice: str = "en-IN-NeerjaExpressiveNeural"
    sarvam_api_key: str = ""

    database_url: str = ""
    supabase_url: str = ""
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768

    resend_api_key: str = ""
    alert_from_email: str = "Saathi Care <onboarding@resend.dev>"
    alert_fallback_email: str = ""
    allowed_origins: str = ""

    # Automated outbound call scheduler (optional Twilio PSTN + in-app ring)
    scheduler_enabled: bool = True
    scheduler_poll_seconds: int = 30
    scheduler_grace_minutes: int = 20
    scheduler_channel: str = "auto"
    public_backend_url: str = "http://127.0.0.1:8000"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so env parsing happens once."""
    return Settings()
