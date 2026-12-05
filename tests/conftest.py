"""Тесты гоняются против настоящего PostgreSQL (TEST_DATABASE_URL); схема — миграциями Alembic."""

import asyncio
import os
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.main import create_app

# По умолчанию — та же СУБД, что у приложения (DATABASE_URL), но отдельная база credits_test.
TEST_DSN = os.environ.get("TEST_DATABASE_URL") or (
    make_url(Settings().database_url).set(database="credits_test").render_as_string(False)
)
ROOT = Path(__file__).resolve().parent.parent
_migrated = False


async def _ensure_database() -> None:
    url = make_url(TEST_DSN)
    admin = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        exists = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        )
        if not exists:
            await conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    await admin.dispose()


def _upgrade_head() -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = TEST_DSN
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


@pytest.fixture
async def settings() -> Settings:
    global _migrated
    if not _migrated:
        await _ensure_database()
        # env.py сам вызывает asyncio.run — запускаем в отдельном потоке.
        await asyncio.to_thread(_upgrade_head)
        _migrated = True
    return Settings(database_url=TEST_DSN, db_pool_size=10, db_max_overflow=30)


@pytest.fixture
async def app(settings):
    """Приложение с настоящим lifespan: engine и пул соединений создаёт само приложение."""
    app = create_app(settings)
    async with LifespanManager(app):
        async with app.state.engine.begin() as conn:
            await conn.execute(
                text("TRUNCATE operations, generations, users RESTART IDENTITY CASCADE")
            )
        yield app


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def engine(app):
    """Движок БД приложения — для тестов ограничений в обход API."""
    return app.state.engine
