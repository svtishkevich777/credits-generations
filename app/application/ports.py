"""Порты: абстракции хранилища, от которых зависят сценарии (use cases)."""

from decimal import Decimal
from typing import Protocol, Self

from app.domain.entities import Generation, GenerationStatus, Operation


class UserRepository(Protocol):
    async def ensure_exists(self, user_id: str) -> None: ...

    async def get_balance(self, user_id: str) -> Decimal | None: ...

    async def credit(self, user_id: str, amount: Decimal) -> Decimal:
        """Атомарно увеличить баланс, вернуть новый."""
        ...

    async def try_debit(self, user_id: str, amount: Decimal) -> Decimal | None:
        """Атомарно списать, если хватает; вернуть новый баланс или None."""
        ...


class GenerationRepository(Protocol):
    async def create(self, user_id: str, cost: Decimal) -> Generation: ...

    async def get(self, generation_id: int) -> Generation | None: ...

    async def finish_if_pending(
        self, generation_id: int, status: GenerationStatus
    ) -> Generation | None:
        """Перевести pending -> status; None, если задача не в pending или её нет."""
        ...

    async def list_page(
        self, user_id: str | None, status: GenerationStatus | None, limit: int, offset: int
    ) -> list[Generation]:
        """Новые сверху; фильтры user_id и status необязательны."""
        ...


class OperationRepository(Protocol):
    async def add_topup_once(self, user_id: str, payment_id: str, amount: Decimal) -> bool:
        """Записать пополнение; False, если payment_id уже был."""
        ...

    async def get_topup(self, payment_id: str) -> Operation | None: ...

    async def add_charge(self, user_id: str, generation_id: int, amount: Decimal) -> None: ...

    async def add_refund(self, user_id: str, generation_id: int, amount: Decimal) -> None: ...

    async def list_for_user(self, user_id: str, limit: int) -> list[Operation]: ...


class UnitOfWork(Protocol):
    """Одна транзакция БД: коммит при успешном выходе, откат при исключении."""

    users: UserRepository
    generations: GenerationRepository
    operations: OperationRepository

    async def __aenter__(self) -> Self: ...

    async def __aexit__(self, *exc_info: object) -> None: ...


class UnitOfWorkFactory(Protocol):
    def __call__(self, *, snapshot: bool = False) -> UnitOfWork:
        """snapshot=True — все чтения из одного снимка (REPEATABLE READ)."""
        ...
