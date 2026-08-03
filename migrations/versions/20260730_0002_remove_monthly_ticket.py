"""Remove the unsupported monthly-ticket fields.

Revision ID: 20260730_0002
Revises: 20260730_0001
Create Date: 2026-07-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20260730_0002"
down_revision: Union[str, None] = "20260730_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table_name not in inspector.get_table_names():
        return False
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name)
    }


def upgrade() -> None:
    for table_name in ("booking_configs", "booking_jobs"):
        if _has_column(table_name, "monthly_ticket"):
            with op.batch_alter_table(table_name) as batch:
                batch.drop_column("monthly_ticket")


def downgrade() -> None:
    for table_name in ("booking_configs", "booking_jobs"):
        if not _has_column(table_name, "monthly_ticket"):
            with op.batch_alter_table(table_name) as batch:
                batch.add_column(
                    sa.Column(
                        "monthly_ticket",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.false(),
                    )
                )
