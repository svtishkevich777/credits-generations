"""ORM-модели SQLAlchemy. Ключевые гарантии — в ограничениях и индексах БД."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Деньги/кредиты: точная десятичная арифметика, 2 знака после запятой.
Money = Numeric(14, 2)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        # Последний рубеж: даже при ошибке в коде баланс не уйдёт в минус.
        CheckConstraint("balance >= 0", name="balance_non_negative"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    balance: Mapped[Decimal] = mapped_column(Money, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GenerationModel(Base):
    __tablename__ = "generations"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'done', 'failed')", name="status_valid"),
        CheckConstraint("cost > 0", name="cost_positive"),
        Index("ix_generations_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'pending'"))
    cost: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OperationModel(Base):
    __tablename__ = "operations"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'topup' AND amount > 0 AND payment_id IS NOT NULL"
            " AND generation_id IS NULL) OR "
            "(kind = 'charge' AND amount < 0 AND payment_id IS NULL"
            " AND generation_id IS NOT NULL) OR "
            "(kind = 'refund' AND amount > 0 AND payment_id IS NULL"
            " AND generation_id IS NOT NULL)",
            name="shape",
        ),
        # Идемпотентность пополнения: один payment_id — одно зачисление.
        Index(
            "uq_operations_payment_id",
            "payment_id",
            unique=True,
            postgresql_where=text("payment_id IS NOT NULL"),
        ),
        # У генерации не больше одного списания и одного возврата.
        Index(
            "uq_operations_generation_id_kind",
            "generation_id",
            "kind",
            unique=True,
            postgresql_where=text("generation_id IS NOT NULL"),
        ),
        Index("ix_operations_user_id_id", "user_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(16))
    amount: Mapped[Decimal] = mapped_column(Money)
    payment_id: Mapped[str | None] = mapped_column(String(128))
    generation_id: Mapped[int | None] = mapped_column(ForeignKey("generations.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
