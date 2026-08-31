"""audit_reports.repo_connection_id — repo-scoped reliability digest lookup (unit D4, ADR 0073)

One additive, nullable column. `get_latest_audit_report` was tenant-only, so an org with
more than one connected repo could have D4's §11 release-sign-off gate attach the wrong
repo's `kind="reliability"` digest. Existing rows stay NULL (ADR 0034 — partial is a valid
state); only call sites that know their repo connection id going forward populate it.

Revision ID: 0029_audit_reports_repo_connection
Revises: 0028_doc_mirror_files
Create Date: 2026-09-01

"""
from alembic import op
import sqlalchemy as sa

revision = "0029_audit_reports_repo_connection"
down_revision = "0028_doc_mirror_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "audit_reports",
        sa.Column("repo_connection_id", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    with op.batch_alter_table("audit_reports") as batch_op:
        batch_op.drop_column("repo_connection_id")
