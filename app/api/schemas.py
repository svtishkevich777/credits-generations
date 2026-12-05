"""DTO запросов и ответов HTTP-слоя."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer, StrictBool

from app.domain.entities import Amount, GenerationStatus, OperationKind, PaymentId, UserId

# Суммы в ответах — JSON-числа (15.5, 10.0), а не строки "15.50".
MoneyOut = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class TopUpRequest(BaseModel):
    user_id: UserId
    payment_id: PaymentId
    amount: Amount


class TopUpResponse(BaseModel):
    user_id: str
    payment_id: str
    amount: MoneyOut
    credited: bool  # False — повтор payment_id, второй раз не зачислено
    balance: MoneyOut


class CreateGenerationRequest(BaseModel):
    user_id: UserId


class CompleteGenerationRequest(BaseModel):
    ok: StrictBool  # только true/false: строки и числа отклоняются


class GenerationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    status: GenerationStatus
    cost: MoneyOut
    created_at: datetime
    completed_at: datetime | None


class GenerationCreatedResponse(GenerationResponse):
    balance: MoneyOut


class CompleteGenerationResponse(GenerationResponse):
    changed: bool  # False — повторный вызов с тем же результатом
    refunded: MoneyOut  # сколько кредитов возвращено этим вызовом
    balance: MoneyOut


class OperationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: OperationKind
    amount: MoneyOut
    payment_id: str | None
    generation_id: int | None
    created_at: datetime


class BalanceResponse(BaseModel):
    user_id: str
    balance: MoneyOut
    operations: list[OperationResponse]
