"""section_claim_checks — the per-claim marks for a brain section version
(ADR 0234, ADR 0236 §2–§3; spec phase-b/85 VD5).

One new table, no existing table altered. Additive, so downgrade drops it.

Revision ID: 0069_section_claim_checks
Revises: 0068_repo_docs
Create Date: 2026-09-30

"""
from alembic import op
import sqlalchemy as sa

revision = "0069_section_claim_checks"
down_revision = "0068_repo_docs"
branch_labels = None
depends_on = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_index("idx_section_claim_checks_section", table_name="section_claim_checks")
    op.drop_table("section_claim_checks")
