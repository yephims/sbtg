"""Add manual shift edit markers

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-18 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.add_column(
        "work_shifts",
        sa.Column(
            "is_manually_edited",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "work_shifts",
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "work_shifts",
        sa.Column("edited_by_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_work_shifts_edited_by_id_users",
        "work_shifts",
        "users",
        ["edited_by_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_work_shifts_edited_by_id_users", "work_shifts", type_="foreignkey")
    op.drop_column("work_shifts", "edited_by_id")
    op.drop_column("work_shifts", "edited_at")
    op.drop_column("work_shifts", "is_manually_edited")
