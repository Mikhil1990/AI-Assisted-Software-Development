"""drop_section_claim_checks — the web app's brain-claim check is retired, and its stored
marks go with it (ADR 0254 §2; spec phase-b/94 VD2).

Drops the table 0069 created. The marks are lost on purpose: they were checked against docs,
not code. No other table is touched, so no signature changes (VD4). Downgrade recreates the
table exactly as 0069 created it, empty.

Revision ID: 0071_drop_section_claim_checks
Revises: 0070_withdraw_pending_drift_checks
Create Date: 2026-10-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0071_drop_section_claim_checks"
down_revision = "0070_withdraw_pending_drift_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("idx_section_claim_checks_section", table_name="section_claim_checks")
    op.drop_table("section_claim_checks")


def downgrade() -> None:
    op.create_table(
        "section_claim_checks",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("baseline_section_id", sa.Text(), nullable=False),
        sa.Column("arc42_section", sa.Text(), nullable=False),
        sa.Column("section_version", sa.Integer(), nullable=False),
        sa.Column("docs_fingerprint", sa.Text(), nullable=False),
        sa.Column("claims_json", sa.Text(), nullable=False),
        sa.Column("limits_json", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "baseline_section_id", "section_version", "docs_fingerprint", name="uq_section_claim_checks_key"
        ),
    )
    op.create_index("idx_section_claim_checks_section", "section_claim_checks", ["tenant_id", "baseline_section_id"])
