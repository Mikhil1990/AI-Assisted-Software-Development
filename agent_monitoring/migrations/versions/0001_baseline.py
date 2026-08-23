"""baseline: the schema as shipped by init_db before Alembic adoption (ADR 0019)

Reflects runs/context_snapshots/approvals/jobs exactly as agent_monitoring/db_sqlite.py
and db_postgres.py created them via CREATE TABLE IF NOT EXISTS — no Phase D changes here.
An existing database is stamped at this revision rather than upgraded through it; only a
fresh install actually runs this upgrade().

Revision ID: 0001_baseline
Revises:
Create Date: 2026-08-23

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("run_id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text()),
        sa.Column("repo", sa.Text()),
        sa.Column("pr_number", sa.Integer()),
        sa.Column("action", sa.Text()),
        sa.Column("deployment_model", sa.Text()),
        sa.Column("status", sa.Text()),
        sa.Column("started_at", sa.Text()),
        sa.Column("completed_at", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("report_chars", sa.Integer()),
        sa.Column("comment_action", sa.Text()),
    )
    op.create_table(
        "context_snapshots",
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.run_id"), primary_key=True),
        sa.Column("context_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.run_id")),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("pr_url", sa.Text()),
        sa.Column("reason", sa.Text()),
        sa.Column("patch_data", sa.Text()),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("resolved_at", sa.Text()),
    )
    op.create_table(
        "jobs",
        sa.Column("job_id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False, server_default="local"),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("args_json", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="1800"),
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.run_id")),
        sa.Column("pid", sa.Integer()),
        sa.Column("error", sa.Text()),
        sa.Column("submitted_at", sa.Text(), nullable=False),
        sa.Column("started_at", sa.Text()),
        sa.Column("completed_at", sa.Text()),
    )
    op.create_index("idx_jobs_status", "jobs", ["status"])
    op.create_index("idx_jobs_tenant", "jobs", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("idx_jobs_tenant", table_name="jobs")
    op.drop_index("idx_jobs_status", table_name="jobs")
    op.drop_table("jobs")
    op.drop_table("approvals")
    op.drop_table("context_snapshots")
    op.drop_table("runs")
