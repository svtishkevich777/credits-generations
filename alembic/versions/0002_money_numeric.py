"""money columns: BIGINT -> NUMERIC(14, 2)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MONEY_COLUMNS = [("users", "balance"), ("generations", "cost"), ("operations", "amount")]


def upgrade() -> None:
    for table, column in MONEY_COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.Numeric(14, 2),
            existing_type=sa.BigInteger(),
            existing_nullable=False,
            postgresql_using=f"{column}::numeric(14, 2)",
        )


def downgrade() -> None:
    # Дробная часть при откате округляется до целого.
    for table, column in MONEY_COLUMNS:
        op.alter_column(
            table,
            column,
            type_=sa.BigInteger(),
            existing_type=sa.Numeric(14, 2),
            existing_nullable=False,
            postgresql_using=f"round({column})::bigint",
        )
