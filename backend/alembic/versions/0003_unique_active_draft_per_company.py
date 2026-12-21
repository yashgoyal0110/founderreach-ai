"""dedupe active drafts and add unique partial index per campaign company

Revision ID: 0003_unique_active_draft_per_company
Revises: 0002_campaign_resume_link
Create Date: 2026-12-21
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_unique_active_draft_per_company"
down_revision = "0002_campaign_resume_link"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Soft-delete duplicate active email_drafts per (campaign_id, company_id),
    #    always keeping SENT > APPROVED > AWAITING_APPROVAL > MANUAL_REVIEW > REJECTED, then newest created_at.
    op.execute(
        """
        WITH ranked AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    PARTITION BY campaign_id, company_id
                    ORDER BY
                        CASE status
                            WHEN 'SENT' THEN 0
                            WHEN 'APPROVED' THEN 1
                            WHEN 'AWAITING_APPROVAL' THEN 2
                            WHEN 'MANUAL_REVIEW' THEN 3
                            WHEN 'REJECTED' THEN 4
                            ELSE 5
                        END,
                        created_at DESC,
                        id DESC
                ) AS rn
            FROM email_drafts
            WHERE deleted_at IS NULL
        )
        UPDATE email_drafts
        SET deleted_at = NOW()
        WHERE id IN (SELECT id FROM ranked WHERE rn > 1);
        """
    )

    # 2. Soft-delete duplicate active contacts per (company_id, lower(full_name)),
    #    preserving any contact referenced by an active draft or sent email, or best email verification status.
    op.execute(
        """
        WITH ranked_contacts AS (
            SELECT
                c.id,
                ROW_NUMBER() OVER (
                    PARTITION BY c.company_id, LOWER(TRIM(c.full_name))
                    ORDER BY
                        CASE WHEN EXISTS (
                            SELECT 1 FROM sent_emails se WHERE se.contact_id = c.id
                        ) THEN 0 ELSE 1 END,
                        CASE WHEN EXISTS (
                            SELECT 1 FROM email_drafts ed WHERE ed.contact_id = c.id AND ed.deleted_at IS NULL
                        ) THEN 0 ELSE 1 END,
                        CASE c.email_verification_status
                            WHEN 'verified' THEN 0
                            WHEN 'unverified' THEN 1
                            WHEN 'unknown' THEN 2
                            ELSE 3
                        END,
                        CASE WHEN c.email IS NOT NULL AND c.email <> '' THEN 0 ELSE 1 END,
                        c.created_at ASC,
                        c.id ASC
                ) AS rn
            FROM contacts c
            WHERE c.deleted_at IS NULL
        )
        UPDATE contacts
        SET deleted_at = NOW()
        WHERE id IN (SELECT id FROM ranked_contacts WHERE rn > 1)
          AND NOT EXISTS (SELECT 1 FROM sent_emails se WHERE se.contact_id = contacts.id)
          AND NOT EXISTS (SELECT 1 FROM email_drafts ed WHERE ed.contact_id = contacts.id AND ed.deleted_at IS NULL);
        """
    )

    # 3. Enforce database-level uniqueness: at most ONE active draft per company per campaign.
    op.create_index(
        "uq_email_drafts_campaign_company_active",
        "email_drafts",
        ["campaign_id", "company_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_email_drafts_campaign_company_active", table_name="email_drafts")
