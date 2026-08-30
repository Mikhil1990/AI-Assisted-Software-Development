"""approvals urgency — age is derived, urgency is raised by another stakeholder (unit S5, ADR 0035 amendment)

Three additive, nullable columns on `approvals`:

- `urgency_raised_by`  — the `user_id` of the stakeholder who raised urgency (never the
  item's own assignee; the route enforces `403` on self-raise)
- `urgency_reason`     — the required written reason; urgency without a reason is noise
  ([ADR 0035](../../../docs/decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) amendment)
- `urgency_raised_at`  — ISO-8601 timestamp of the raise

There is **no** age column: `age_days` is derived from `approvals.created_at` on every read
(a stored age is wrong the moment it is written). Plain `ADD COLUMN` on both dialects — no
`CHECK`, no SQLite table-recreate (the `0015_approvals_assigned_to` pattern). No backfill.

Additive only: no change to `approvals.type` / `status` / `patch_data`, `dossiers`,
`claims_json`, or `recommendations`.

Revision ID: 0022_approvals_urgency
Revises: 0021_recommendations
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0022_approvals_urgency"
down_revision = "0021_recommendations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approvals", sa.Column("urgency_raised_by", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("urgency_reason", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("urgency_raised_at", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("urgency_raised_at")
        batch_op.drop_column("urgency_reason")
        batch_op.drop_column("urgency_raised_by")
