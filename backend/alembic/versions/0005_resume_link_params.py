"""add optional resume link query params to campaigns

Revision ID: 0005_resume_link_params
Revises: 0004_user_login_token
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_resume_link_params"
down_revision = "0004_user_login_token"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("resume_link_params", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("campaigns", "resume_link_params")
