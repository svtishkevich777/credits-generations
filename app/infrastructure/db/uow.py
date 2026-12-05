from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.db.repositories import (
    SqlGenerationRepository,
    SqlOperationRepository,
    SqlUserRepository,
)


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], snapshot: bool) -> None:
        self._session_factory = session_factory
        self._snapshot = snapshot

    async def __aenter__(self) -> Self:
        self._session = self._session_factory()
        if self._snapshot:
            await self._session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        self.users = SqlUserRepository(self._session)
        self.generations = SqlGenerationRepository(self._session)
        self.operations = SqlOperationRepository(self._session)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                await self._session.commit()
            else:
                await self._session.rollback()
        finally:
            await self._session.close()


class SqlAlchemyUnitOfWorkFactory:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    def __call__(self, *, snapshot: bool = False) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(self._session_factory, snapshot)
