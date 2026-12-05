"""Доменные сущности (Pydantic-модели) без зависимости от БД и HTTP."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

USER_ID_PATTERN = r"^[A-Za-z0-9_.:@-]+$"
UserId = Annotated[str, Field(min_length=1, max_length=64, pattern=USER_ID_PATTERN)]
PaymentId = Annotated[str, Field(min_length=1, max_length=128)]

# Деньги/кредиты: Decimal с двумя знаками после запятой (в БД — NUMERIC(14, 2)).
MONEY_MAX_DIGITS = 14
MONEY_DECIMAL_PLACES = 2
Money = Annotated[Decimal, Field(max_digits=MONEY_MAX_DIGITS, decimal_places=MONEY_DECIMAL_PLACES)]


def _number_only(value: object) -> object:
    """Сумма во входных данных — только JSON-число: строки, bool и null отклоняются."""
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        raise ValueError("must be a number")
    return value


# Сумма пополнения: число > 0, не больше 2 знаков после запятой, не больше 1 000 000 000.
Amount = Annotated[
    Decimal,
    BeforeValidator(_number_only),
    Field(
        gt=0,
        le=1_000_000_000,
        max_digits=MONEY_MAX_DIGITS,
        decimal_places=MONEY_DECIMAL_PLACES,
    ),
]


class Entity(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)


class GenerationStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"

    @classmethod
    def from_provider(cls, ok: bool) -> "GenerationStatus":
        return cls.DONE if ok else cls.FAILED


class OperationKind(StrEnum):
    TOPUP = "topup"
    CHARGE = "charge"
    REFUND = "refund"


class Generation(Entity):
    id: int
    user_id: str
    status: GenerationStatus
    cost: Money
    created_at: datetime
    completed_at: datetime | None = None


class Operation(Entity):
    id: int
    user_id: str
    kind: OperationKind
    amount: Money  # знаковая: topup/refund > 0, charge < 0
    payment_id: str | None = None
    generation_id: int | None = None
    created_at: datetime
