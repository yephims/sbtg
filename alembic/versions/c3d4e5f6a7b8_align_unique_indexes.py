"""Align unique constraints with model unique indexes

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-11-18 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.drop_constraint("uq_users_telegram_id", "users", type_="unique")
    op.drop_index("ix_users_telegram_id", table_name="users")
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"], unique=True)

    op.drop_constraint("uq_magic_tokens_token_hash", "magic_tokens", type_="unique")
    op.drop_index("ix_magic_tokens_token_hash", table_name="magic_tokens")
    op.create_index("ix_magic_tokens_token_hash", "magic_tokens", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_magic_tokens_token_hash", table_name="magic_tokens")
    op.create_index("ix_magic_tokens_token_hash", "magic_tokens", ["token_hash"], unique=False)
    op.create_unique_constraint("uq_magic_tokens_token_hash", "magic_tokens", ["token_hash"])

    op.drop_index("ix_users_telegram_id", table_name="users")
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"], unique=False)
    op.create_unique_constraint("uq_users_telegram_id", "users", ["telegram_id"])
