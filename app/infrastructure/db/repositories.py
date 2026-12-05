"""Реализации портов на SQLAlchemy. Изменения баланса и статусов — одиночные
атомарные UPDATE/INSERT с условием, без схемы «прочитать → проверить → записать»."""

from decimal import Decimal

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import Generation, GenerationStatus, Operation, OperationKind
from app.infrastructure.db.models import GenerationModel, OperationModel, UserModel

users = UserModel.__table__
generations = GenerationModel.__table__
operations = OperationModel.__table__


class SqlUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def ensure_exists(self, user_id: str) -> None:
        stmt = pg_insert(users).values(id=user_id).on_conflict_do_nothing(index_elements=["id"])
        await self._s.execute(stmt)

    async def get_balance(self, user_id: str) -> Decimal | None:
        return await self._s.scalar(select(users.c.balance).where(users.c.id == user_id))

    async def credit(self, user_id: str, amount: Decimal) -> Decimal:
        stmt = (
            update(users)
            .where(users.c.id == user_id)
            .values(balance=users.c.balance + amount)
            .returning(users.c.balance)
        )
        return (await self._s.execute(stmt)).scalar_one()

    async def try_debit(self, user_id: str, amount: Decimal) -> Decimal | None:
        # Проверка и списание в одном операторе. Параллельные запросы ждут блокировку
        # строки users, а после неё PostgreSQL перепроверяет WHERE на свежей версии.
        stmt = (
            update(users)
            .where(users.c.id == user_id, users.c.balance >= amount)
            .values(balance=users.c.balance - amount)
            .returning(users.c.balance)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()


class SqlGenerationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(self, user_id: str, cost: Decimal) -> Generation:
        stmt = insert(generations).values(user_id=user_id, cost=cost).returning(*generations.c)
        row = (await self._s.execute(stmt)).one()
        return Generation.model_validate(row._mapping)

    async def get(self, generation_id: int) -> Generation | None:
        stmt = select(generations).where(generations.c.id == generation_id)
        row = (await self._s.execute(stmt)).one_or_none()
        return None if row is None else Generation.model_validate(row._mapping)

    async def finish_if_pending(
        self, generation_id: int, status: GenerationStatus
    ) -> Generation | None:
        # Переход из pending выполняет ровно один запрос; остальные после ожидания
        # блокировки видят финальный статус и ничего не обновляют.
        stmt = (
            update(generations)
            .where(
                generations.c.id == generation_id,
                generations.c.status == GenerationStatus.PENDING,
            )
            .values(status=status, completed_at=func.now())
            .returning(*generations.c)
        )
        row = (await self._s.execute(stmt)).one_or_none()
        return None if row is None else Generation.model_validate(row._mapping)

    async def list_page(
        self, user_id: str | None, status: GenerationStatus | None, limit: int, offset: int
    ) -> list[Generation]:
        stmt = select(generations).order_by(generations.c.id.desc()).limit(limit).offset(offset)
        if user_id is not None:
            stmt = stmt.where(generations.c.user_id == user_id)
        if status is not None:
            stmt = stmt.where(generations.c.status == status)
        rows = (await self._s.execute(stmt)).all()
        return [Generation.model_validate(r._mapping) for r in rows]


class SqlOperationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def add_topup_once(self, user_id: str, payment_id: str, amount: Decimal) -> bool:
        # Уникальный индекс по payment_id: при гонке второй INSERT ждёт коммита
        # первого и получает конфликт — DO NOTHING, без зачисления.
        stmt = (
            pg_insert(operations)
            .values(user_id=user_id, kind=OperationKind.TOPUP, amount=amount, payment_id=payment_id)
            .on_conflict_do_nothing(
                index_elements=["payment_id"],
                index_where=operations.c.payment_id.is_not(None),
            )
            .returning(operations.c.id)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none() is not None

    async def get_topup(self, payment_id: str) -> Operation | None:
        stmt = select(operations).where(operations.c.payment_id == payment_id)
        row = (await self._s.execute(stmt)).one_or_none()
        return None if row is None else Operation.model_validate(row._mapping)

    async def add_charge(self, user_id: str, generation_id: int, amount: Decimal) -> None:
        await self._add(user_id, OperationKind.CHARGE, -amount, generation_id)

    async def add_refund(self, user_id: str, generation_id: int, amount: Decimal) -> None:
        # Второй возврат по той же генерации запрещён уникальным индексом.
        await self._add(user_id, OperationKind.REFUND, amount, generation_id)

    async def list_for_user(self, user_id: str, limit: int) -> list[Operation]:
        stmt = (
            select(operations)
            .where(operations.c.user_id == user_id)
            .order_by(operations.c.id.desc())
            .limit(limit)
        )
        rows = (await self._s.execute(stmt)).all()
        return [Operation.model_validate(r._mapping) for r in rows]

    async def _add(
        self, user_id: str, kind: OperationKind, amount: Decimal, generation_id: int
    ) -> None:
        await self._s.execute(
            insert(operations).values(
                user_id=user_id, kind=kind, amount=amount, generation_id=generation_id
            )
        )
