"""init

Revision ID: 5de44f446f2e
Revises:
Create Date: 2026-10-26 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5de44f446f2e"
down_revision: Union[str, None] = None
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # users
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("telegram_id", sa.BIGINT(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column(
            "role",
            sa.Enum("worker", "manager", "admin", name="user_role", native_enum=False),
            nullable=False,
            server_default="worker",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("telegram_id", name="uq_users_telegram_id"),
    )
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"], unique=False)

    # sites
    op.create_table(
        "sites",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    # work_shifts
    op.create_table(
        "work_shifts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("site_id", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_lat", sa.Float(), nullable=True),
        sa.Column("start_lon", sa.Float(), nullable=True),
        sa.Column("end_lat", sa.Float(), nullable=True),
        sa.Column("end_lon", sa.Float(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("active", "completed", "auto_closed", name="shift_status", native_enum=False),
            nullable=False,
            server_default="active",
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_reason", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_work_shifts_user_id_users", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["site_id"], ["sites.id"], name="fk_work_shifts_site_id_sites", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_work_shifts_one_active_per_user",
        "work_shifts",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_index("ix_work_shifts_start_time", "work_shifts", ["start_time"], unique=False)
    op.create_index("ix_work_shifts_user_id", "work_shifts", ["user_id"], unique=False)
    op.create_index("ix_work_shifts_site_id", "work_shifts", ["site_id"], unique=False)

    # shift_photos
    op.create_table(
        "shift_photos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("shift_id", sa.Integer(), nullable=False),
        sa.Column("tg_file_id", sa.String(length=255), nullable=False),
        sa.Column("local_path", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["shift_id"],
            ["work_shifts.id"],
            name="fk_shift_photos_shift_id_work_shifts",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shift_photos_shift_id", "shift_photos", ["shift_id"], unique=False)

    # magic_tokens
    op.create_table(
        "magic_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_magic_tokens_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_magic_tokens_token_hash"),
    )
    op.create_index("ix_magic_tokens_token_hash", "magic_tokens", ["token_hash"], unique=False)
    op.create_index("ix_magic_tokens_user_id", "magic_tokens", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_magic_tokens_user_id", table_name="magic_tokens")
    op.drop_index("ix_magic_tokens_token_hash", table_name="magic_tokens")
    op.drop_table("magic_tokens")

    op.drop_index("ix_shift_photos_shift_id", table_name="shift_photos")
    op.drop_table("shift_photos")

    op.drop_index("ix_work_shifts_site_id", table_name="work_shifts")
    op.drop_index("ix_work_shifts_user_id", table_name="work_shifts")
    op.drop_index("ix_work_shifts_start_time", table_name="work_shifts")
    op.drop_index("ix_work_shifts_one_active_per_user", table_name="work_shifts")
    op.drop_table("work_shifts")

    op.drop_table("sites")

    op.drop_index("ix_users_telegram_id", table_name="users")
    op.drop_table("users")
