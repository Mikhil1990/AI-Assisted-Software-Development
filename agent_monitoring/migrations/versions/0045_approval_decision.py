"""approvals decision column — kill / hold / recycle / approve_with_conditions
(unit D12, ADR 0102 §1)

Two additive, nullable columns on `approvals`:

- `decision`   — the verb the reviewer actually invoked: `approve`,
  `approve_with_conditions`, `reject`, `kill`, `hold`, `recycle`. `approvals.status`
  keeps exactly its three existing values (`pending|approved|rejected`, plus the
  pre-existing `withdrawn`/terminal-failure values written by unrelated dispatch
  branches) — widening `status` itself would mean auditing every one of the ~14
  branches that read it. `decision` is `NULL` on every row written before this change
  and on every row resolved through a path that predates the verb set.
- `conditions` — JSON array of condition strings recorded by `approve_with_conditions`.
  Nothing verifies a condition (ADR 0102 §1 Consequences) — it travels with the
  approval (and, when the caller names a packet, is copied onto that packet's
  `payload_json`) purely for a downstream signer to read.

Plain `ADD COLUMN` on both dialects, same shape as `0022_approvals_urgency`. No backfill,
no change to `status`, `type`, `patch_data`, `reason`, or any other existing column.

Revision ID: 0045_approval_decision
Revises: 0044_packets_table
Create Date: 2026-09-06

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0045_approval_decision"
down_revision = "0044_packets_table"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approvals", sa.Column("decision", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("conditions", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("conditions")
        batch_op.drop_column("decision")
