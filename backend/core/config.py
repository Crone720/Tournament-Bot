from __future__ import annotations

from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):


    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


    bot_token: str = Field(default="", alias="BOT_TOKEN")
    bot_owner_id: int = Field(default=0, alias="BOT_OWNER_ID")
    discord_client_id: str = Field(default="", alias="DISCORD_CLIENT_ID")
    discord_client_secret: str = Field(default="", alias="DISCORD_CLIENT_SECRET")
    discord_redirect_uri: str = Field(
        default="https://example.com/callback",
        alias="DISCORD_REDIRECT_URI",
    )
    api_session_secret: str = Field(default="", alias="API_SESSION_SECRET")
    web_base_url: str = Field(default="https://example.com", alias="WEB_BASE_URL")
    api_cors_origins: str = Field(
        default="https://example.com",
        alias="API_CORS_ORIGINS",
    )


    mysql_host: str = Field(default="127.0.0.1", alias="MYSQL_HOST")
    mysql_port: int = Field(default=3306, alias="MYSQL_PORT")
    mysql_user: str = Field(default="tournament_bot", alias="MYSQL_USER")
    mysql_password: str = Field(default="", alias="MYSQL_PASSWORD")
    mysql_database: str = Field(default="tournament_bot", alias="MYSQL_DATABASE")


    database_url_override: str | None = Field(default=None, alias="DATABASE_URL_OVERRIDE")


    google_service_account_file: str = Field(default="", alias="GOOGLE_SERVICE_ACCOUNT_FILE")
    google_spreadsheet_id: str = Field(default="", alias="GOOGLE_SPREADSHEET_ID")


    timezone: str = Field(default="UTC", alias="TIMEZONE")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


    db_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, alias="DB_MAX_OVERFLOW")
    scheduler_poll_interval: int = Field(default=15, alias="SCHEDULER_POLL_INTERVAL")
    sheets_sync_interval: int = Field(default=10, alias="SHEETS_SYNC_INTERVAL")

    @property
    def mysql_async_url(self) -> str:

        if self.database_url_override:
            return self.database_url_override
        user = quote_plus(self.mysql_user)
        password = quote_plus(self.mysql_password)
        return (
            f"mysql+aiomysql://{user}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            "?charset=utf8mb4"
        )

    @property
    def mysql_sync_url(self) -> str:

        if self.database_url_override:
            return self.database_url_override.replace("+aiosqlite", "").replace(
                "+aiomysql", "+pymysql"
            )
        user = quote_plus(self.mysql_user)
        password = quote_plus(self.mysql_password)
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            "?charset=utf8mb4"
        )

    @property
    def google_sheets_configured(self) -> bool:

        return bool(self.google_service_account_file and self.google_spreadsheet_id)


@lru_cache(maxsize=1)
def get_settings() -> Settings:

    return Settings()
