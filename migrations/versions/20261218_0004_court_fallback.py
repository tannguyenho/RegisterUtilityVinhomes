"""Prioritised time slots, automatic court mode and frozen booking candidates.

Revision ID: 20261218_0004
Revises: 20260823_0003
Create Date: 2026-12-18
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261218_0004"
down_revision: Union[str, None] = "20260823_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("booking_configs") as batch:
        batch.add_column(sa.Column("time_constraint_ids", sa.Text(), nullable=True))
        batch.add_column(
            sa.Column("place_mode", sa.String(length=8), nullable=False, server_default="exact")
        )

    with op.batch_alter_table("booking_jobs") as batch:
        batch.add_column(sa.Column("time_constraint_ids", sa.Text(), nullable=True))
        batch.add_column(
            sa.Column("place_mode", sa.String(length=8), nullable=False, server_default="exact")
        )
        batch.add_column(sa.Column("candidates", sa.Text(), nullable=True))
        batch.add_column(sa.Column("candidate_outcomes", sa.Text(), nullable=True))
        batch.add_column(
            sa.Column("submission_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch.alter_column("place_id", existing_type=sa.Integer(), nullable=True)
        batch.alter_column("place_utility_id", existing_type=sa.Integer(), nullable=True)

    # Existing rows become a one-slot list in exact mode.
    for table in ("booking_configs", "booking_jobs"):
        op.execute(
            f"UPDATE {table} SET time_constraint_ids = '[' || time_constraint_id || ']' "
            "WHERE time_constraint_id IS NOT NULL AND time_constraint_ids IS NULL"
        )


def downgrade() -> None:
    # Jobs armed in automatic mode have no single court; they cannot be represented
    # by the previous schema.
    op.execute("DELETE FROM job_logs WHERE job_id IN (SELECT id FROM booking_jobs WHERE place_id IS NULL)")
    op.execute("DELETE FROM booking_jobs WHERE place_id IS NULL")
    with op.batch_alter_table("booking_jobs") as batch:
        batch.alter_column("place_utility_id", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("place_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_column("submission_count")
        batch.drop_column("candidate_outcomes")
        batch.drop_column("candidates")
        batch.drop_column("place_mode")
        batch.drop_column("time_constraint_ids")

    with op.batch_alter_table("booking_configs") as batch:
        batch.drop_column("place_mode")
        batch.drop_column("time_constraint_ids")
