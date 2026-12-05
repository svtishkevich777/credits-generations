from decimal import Decimal
from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Подключение к PostgreSQL — из .env (шаблон: example.env). Значений по умолчанию
    # для логина и пароля нет: без .env сервис не стартует.
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    # Полная строка подключения; если задана, имеет приоритет над POSTGRES_*.
    database_url: str | None = None

    db_pool_size: int = Field(10, ge=1)
    db_max_overflow: int = Field(20, ge=0)
    db_echo: bool = False

    generation_cost: Decimal = Field(Decimal("10.00"), gt=0, decimal_places=2)

    @model_validator(mode="after")
    def _build_database_url(self) -> "Settings":
        if self.database_url is None:
            self.database_url = URL.create(
                "postgresql+asyncpg",
                username=self.postgres_user,
                password=self.postgres_password.get_secret_value(),
                host=self.postgres_host,
                port=self.postgres_port,
                database=self.postgres_db,
            ).render_as_string(hide_password=False)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
