"""approvals.job_id (Phase 2 spec 04, task 02, Step 5)

Additive nullable column recording the `jobs.job_id` an approval's post-approval action
was submitted as, when that action goes through `agent_core.orchestrator.enqueue_job`
(currently only `feature_spec_build` approvals — `code_correction_patch` still acts
inline via `apply_and_propose_patch`, so its rows leave this column null). Follows
0003_tenant_scoping_backfill's additive-column style; no backfill needed since no
approval predates this column having a job to record.

Revision ID: 0011_approval_job_id
Revises: 0010_sessions
Create Date: 2026-08-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0011_approval_job_id"
down_revision = "0010_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approvals", sa.Column("job_id", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("job_id")
