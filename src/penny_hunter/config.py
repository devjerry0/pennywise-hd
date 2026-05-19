from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="PH_", extra="ignore")

    database_url: str = "sqlite:///./data/penny_hunter.db"
    store_ids: list[str] = Field(default_factory=lambda: ["6843"])
    zip_code: str = "33701"

    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None


settings = Settings()
