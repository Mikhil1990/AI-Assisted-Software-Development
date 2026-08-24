"""audit_reports table (Phase 4 spec 01 — Compliance & Architecture Audit, task 02)

Persists one row per `agent-cli audit` run: the deterministic findings (Task 01's
`run_deterministic_pass` output, stable ordering), the LLM narrative (nullable — a failed
LLM pass degrades the report rather than losing it), and a fingerprint hashed over the
deterministic findings only (never the narrative), so "nothing changed since last week" is
a computable claim and the delta view can diff against the previous row of the same `kind`.

Revision ID: 0013_audit_reports
Revises: 0012_schedules
Create Date: 2026-08-25

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0013_audit_reports"
down_revision = "0012_schedules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_reports",
        sa.Column("report_id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False, server_default="local"),
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.run_id"), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("findings_json", sa.Text(), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=True),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index("idx_audit_reports_kind", "audit_reports", ["kind", "created_at"])


def downgrade() -> None:
    op.drop_table("audit_reports")
