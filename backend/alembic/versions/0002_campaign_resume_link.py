"""add campaign resume link fields

Revision ID: 0002_campaign_resume_link
Revises: 0001_initial_schema
Create Date: 2026-12-19
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_campaign_resume_link"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("include_resume_link", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("campaigns", sa.Column("resume_link_url", sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column("campaigns", "resume_link_url")
    op.drop_column("campaigns", "include_resume_link")
