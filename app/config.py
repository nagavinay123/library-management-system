"""Settings, read from environment variables or a local .env file."""

from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLite is the zero-setup fallback. Set DATABASE_URL to use MySQL (see .env.example).
    database_url: str = "sqlite:///library.db"
    max_books_per_member: int = 3
    loan_days: int = 14
    fine_per_day: Decimal = Decimal("0.50")


settings = Settings()
