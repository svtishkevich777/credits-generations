"""Сценарии (use cases). Транзакционные гарантии обеспечивают атомарные операции
репозиториев и ограничения БД; сценарии только выстраивают шаги в одной транзакции."""

from dataclasses import dataclass
from decimal import Decimal

from app.application.ports import UnitOfWorkFactory
from app.domain.entities import Generation, GenerationStatus, Operation
from app.domain.errors import (
    GenerationAlreadyFinishedError,
    GenerationNotFoundError,
    InsufficientCreditsError,
    PaymentConflictError,
)

ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class TopUpResult:
    credited: bool  # False — повтор payment_id
    balance: Decimal


@dataclass(frozen=True, slots=True)
class CreateGenerationResult:
    generation: Generation
    balance: Decimal


@dataclass(frozen=True, slots=True)
class CompleteGenerationResult:
    generation: Generation
    changed: bool  # False — повтор с тем же результатом
    refunded: Decimal
    balance: Decimal


@dataclass(frozen=True, slots=True)
class BalanceView:
    user_id: str
    balance: Decimal
    operations: list[Operation]


class TopUp:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    async def __call__(self, user_id: str, payment_id: str, amount: Decimal) -> TopUpResult:
        async with self._uow() as uow:
            await uow.users.ensure_exists(user_id)
            if await uow.operations.add_topup_once(user_id, payment_id, amount):
                return TopUpResult(credited=True, balance=await uow.users.credit(user_id, amount))

            previous = await uow.operations.get_topup(payment_id)
            if previous is None or previous.user_id != user_id or previous.amount != amount:
                raise PaymentConflictError
            return TopUpResult(credited=False, balance=await uow.users.get_balance(user_id) or ZERO)


class CreateGeneration:
    def __init__(self, uow: UnitOfWorkFactory, cost: Decimal) -> None:
        self._uow = uow
        self._cost = cost

    async def __call__(self, user_id: str) -> CreateGenerationResult:
        async with self._uow() as uow:
            balance = await uow.users.try_debit(user_id, self._cost)
            if balance is None:
                raise InsufficientCreditsError
            generation = await uow.generations.create(user_id, self._cost)
            await uow.operations.add_charge(user_id, generation.id, self._cost)
            return CreateGenerationResult(generation=generation, balance=balance)


class CompleteGeneration:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    async def __call__(self, generation_id: int, ok: bool) -> CompleteGenerationResult:
        target = GenerationStatus.from_provider(ok)
        async with self._uow() as uow:
            generation = await uow.generations.finish_if_pending(generation_id, target)
            if generation is not None:
                refunded = ZERO
                if target is GenerationStatus.FAILED:
                    await uow.operations.add_refund(
                        generation.user_id, generation.id, generation.cost
                    )
                    await uow.users.credit(generation.user_id, generation.cost)
                    refunded = generation.cost
                balance = await uow.users.get_balance(generation.user_id) or ZERO
                return CompleteGenerationResult(generation, True, refunded, balance)

            generation = await uow.generations.get(generation_id)
            if generation is None:
                raise GenerationNotFoundError
            if generation.status != target:
                raise GenerationAlreadyFinishedError(generation.status)
            balance = await uow.users.get_balance(generation.user_id) or ZERO
            return CompleteGenerationResult(generation, False, ZERO, balance)


class GetGeneration:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    async def __call__(self, generation_id: int) -> Generation:
        async with self._uow() as uow:
            generation = await uow.generations.get(generation_id)
        if generation is None:
            raise GenerationNotFoundError
        return generation


class GetBalance:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    async def __call__(self, user_id: str, limit: int) -> BalanceView:
        async with self._uow(snapshot=True) as uow:
            balance = await uow.users.get_balance(user_id)
            operations = await uow.operations.list_for_user(user_id, limit)
        return BalanceView(user_id=user_id, balance=balance or ZERO, operations=operations)


class ListGenerations:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    async def __call__(
        self,
        user_id: str | None = None,
        status: GenerationStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Generation]:
        async with self._uow() as uow:
            return await uow.generations.list_page(user_id, status, limit, offset)
