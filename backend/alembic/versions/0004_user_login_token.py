"""add per-user login token columns

Revision ID: 0004_user_login_token
Revises: 0003_unique_active_draft
Create Date: 2026-12-21
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0004_user_login_token"
down_revision = "0003_unique_active_draft"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("login_token_hash", sa.String(length=128), nullable=True))
    op.add_column("users", sa.Column("login_token_encrypted", sa.Text(), nullable=True))
    op.create_index("ix_users_login_token_hash", "users", ["login_token_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_login_token_hash", table_name="users")
    op.drop_column("users", "login_token_encrypted")
    op.drop_column("users", "login_token_hash")
