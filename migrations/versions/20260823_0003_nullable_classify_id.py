"""Allow new bookings without a provider classification.

Revision ID: 20260823_0003
Revises: 20260730_0002
Create Date: 2026-08-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20260823_0003"
down_revision: Union[str, None] = "20260730_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("booking_jobs") as batch:
        batch.alter_column(
            "classify_id",
            existing_type=sa.Integer(),
            nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("booking_jobs") as batch:
        batch.alter_column(
            "classify_id",
            existing_type=sa.Integer(),
            nullable=False,
        )
