from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_api_id: int = Field(default=0, alias="TELEGRAM_API_ID")
    telegram_api_hash: str = Field(default="", alias="TELEGRAM_API_HASH")

    sessions_dir: Path = Field(default=Path("./data/sessions"), alias="SESSIONS_DIR")
    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/tg_broadcast.db", alias="DATABASE_URL"
    )

    admin_username: str = Field(default="admin", alias="ADMIN_USERNAME")
    admin_password: str = Field(default="change_me", alias="ADMIN_PASSWORD")
    secret_key: str = Field(default="change_me", alias="SECRET_KEY")

    health_check_interval: int = Field(default=600, alias="HEALTH_CHECK_INTERVAL")

    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")


settings = Settings()
settings.sessions_dir.mkdir(parents=True, exist_ok=True)
