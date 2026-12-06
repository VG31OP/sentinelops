"""Application configuration for SentinelOps Control Plane."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    app_name: str = "SentinelOps Control Plane"
    app_version: str = "1.0.0"
    environment: str = "development"
    bootstrap_token: str = "dev-bootstrap-token"
    jwt_secret: str = "dev-jwt-secret-change-in-production"
    jwt_expire_minutes: int = 60 * 24
    heartbeat_interval_seconds: int = 15
    agent_offline_threshold_seconds: int = 45
    rate_limit_requests_per_minute: int = 120
    database_url: str = "sqlite:///./sentinelops.db"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    alert_email_to: str = ""

    model_config = SettingsConfigDict(env_prefix="SENTINEL_", extra="ignore")


settings = Settings()
