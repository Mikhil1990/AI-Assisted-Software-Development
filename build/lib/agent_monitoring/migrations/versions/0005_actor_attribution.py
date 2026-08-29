"""Actor chain & attribution trail (Phase D spec 03, D1/D4/D5/D6)

Three additive, nullable text columns — no FK enforced (D5: `runs.initiated_by`/
`jobs.initiated_by` may hold a `users.id` for hosted/signed-in runs, or a free-text
label such as a git email or the literal "unknown" for local/anonymous runs; a hard
FK would make the free-text case impossible). `runs.initiated_by` is set once at
`record_run_start` and never rewritten (D4, append-only). `approvals.resolved_by`
is `resolved_by`, no paired `persona` column (D6).

Revision ID: 0005_actor_attribution
Revises: 0004_org_agent_settings
Create Date: 2026-08-23

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005_actor_attribution"
down_revision = "0004_org_agent_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("initiated_by", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("initiated_by", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("resolved_by", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("resolved_by")
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_column("initiated_by")
    with op.batch_alter_table("runs") as batch_op:
        batch_op.drop_column("initiated_by")
