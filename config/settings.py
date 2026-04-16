"""
Centralized Pydantic configuration for the Trading Signals Bot.
All settings are loaded from environment variables via .env file.
"""
from functools import lru_cache
from typing import Set

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Telegram Configuration
    telegram_bot_token: str
    telegram_webhook_url: str = ""  # Optional: for setting webhook mode
    telegram_admin_ids: str = ""  # Comma-separated string of admin IDs

    # Qwen AI Configuration (Alibaba Cloud OpenAI-compatible API)
    qwen_api_key: str
    qwen_api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_model: str = "qwen-plus"

    # TradingView Webhook Configuration
    tradingview_secret: str
    tradingview_host: str = "0.0.0.0"
    tradingview_port: int = 8000

    # Database Configuration
    database_path: str = "data/signals.db"

    # Application Settings
    app_name: str = "Tadawul Trend Signals Bot"
    app_version: str = "1.0.0"
    log_level: str = "INFO"
    
    # Risk Management Defaults
    default_risk_percent: float = 1.0  # 1% risk per trade
    min_reward_ratio: float = 2.0  # Minimum 1:2 reward-to-risk ratio

    @property
    def admin_ids(self) -> Set[int]:
        """Return admin IDs as a set of integers parsed from comma-separated string."""
        if not self.telegram_admin_ids:
            return set()
        try:
            return {int(x.strip()) for x in self.telegram_admin_ids.split(",") if x.strip()}
        except ValueError:
            return set()


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.
    Using lru_cache ensures settings are loaded only once.
    """
    return Settings()
