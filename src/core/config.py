from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # API-ключи (обязательны для соответствующих адаптеров)
    OPENROUTER_API_KEY: Optional[str] = None
    SERPER_API_KEY: Optional[str] = None
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    DISCORD_BOT_TOKEN: Optional[str] = None

    # Модели — Task 7.6: LLM Role Specialization
    MODEL: str = "openai/gpt-4o-mini"
    MODEL_THINK: Optional[str] = None
    MODEL_ACT: Optional[str] = None
    MODEL_REFLECT: Optional[str] = None

    # Локальная модель
    USE_LOCAL: bool = False
    LOCAL_URL: str = "http://localhost:1234/api/v1"
    LOCAL_MODEL: str = "zai-org/glm-4.7-flash"

    # Qwen CLI
    USE_QWEN_CLI: bool = False
    QWEN_COMMAND: str = "qwen"

    # Gemini CLI
    USE_GEMINI_CLI: bool = False
    GEMINI_COMMAND: Optional[str] = None

    # Поведение бота
    SILENCE_THRESHOLD: int = 40
    COOLDOWN: int = 5
    PROACTIVE_INTERVAL: int = 60
    PROACTIVE_DELAY: int = 3600
    ADMIN_ID: Optional[int] = None

    # Observability
    SENTRY_DSN: Optional[str] = None
    LOG_ENV: str = "production"
