"""activity feed indexes — supporting indexes for `_ACTIVITY_CTE`/`list_activity`, which
feeds both `GET /api/activity` and `GET /api/activity/stream` (polled every 2.5s per open
tab).

Without these, a freshly migrated DB plans the query as `SCAN runs` (every org),
`SEARCH jobs USING AUTOMATIC COVERING INDEX (run_id=?)` (rebuilt per query), and a
correlated `SCAN approvals` for the `waiting_on_human` check. `approvals(tenant_id,
status)` also serves `list_approvals`, which `/api/stats`, `/api/dossiers/{id}` and
`annotate_request` call unbounded.

Revision ID: 0066_activity_feed_indexes
Revises: 0065_dossier_feature_brief
Create Date: 2026-09-25

"""
from alembic import op

revision = "0066_activity_feed_indexes"
down_revision = "0065_dossier_feature_brief"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("idx_runs_tenant_started", "runs", ["tenant_id", "started_at"])
    op.create_index("idx_jobs_run_id", "jobs", ["run_id"])
    op.create_index("idx_approvals_run_status", "approvals", ["run_id", "status"])
    op.create_index("idx_approvals_tenant_status", "approvals", ["tenant_id", "status"])


def downgrade() -> None:
    op.drop_index("idx_approvals_tenant_status", table_name="approvals")
    op.drop_index("idx_approvals_run_status", table_name="approvals")
    op.drop_index("idx_jobs_run_id", table_name="jobs")
    op.drop_index("idx_runs_tenant_started", table_name="runs")
