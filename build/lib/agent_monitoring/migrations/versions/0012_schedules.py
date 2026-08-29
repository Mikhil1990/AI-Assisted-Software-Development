"""schedules table (Phase 4 spec 03 — Scheduled Audit Runner, task 01)

The submitter for the shared cron/timer trigger Case 6 (Compliance & Architecture Audit)
and Case 7 (Infra & Messaging Digest) both depend on. A schedule is a (cron, action, argv)
triple that `agent_core/scheduler.py` (task 02) evaluates on a tick and, when due, submits
via `agent_core.orchestrator.enqueue_job()` — the same queue every other job source uses,
never a direct execution path. `last_fired_at` is an audit field only, not a catch-up
cursor: a schedule missed while the process was down fires at its next future slot rather
than being backfilled (spec-plan.md Verified Decision 2). `last_job_id` references the
`jobs` row a firing produced, so a scheduled run is inspectable exactly like a manual one.

Revision ID: 0012_schedules
Revises: 0011_approval_job_id
Create Date: 2026-08-25

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0012_schedules"
down_revision = "0011_approval_job_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "schedules",
        sa.Column("schedule_id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False, server_default="local"),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("cron", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("args_json", sa.Text(), nullable=False),
        sa.Column("overlap_policy", sa.Text(), nullable=False, server_default="skip"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="1800"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_fired_at", sa.Text(), nullable=True),
        sa.Column("last_job_id", sa.Text(), sa.ForeignKey("jobs.job_id"), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index("idx_schedules_enabled", "schedules", ["enabled"])
    op.create_index("idx_schedules_tenant", "schedules", ["tenant_id"])


def downgrade() -> None:
    op.drop_table("schedules")
