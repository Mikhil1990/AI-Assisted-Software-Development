"""runs gain the admission provenance that joins them to a work request: dossier_id,
packet_id (unit D14, ADR 0107 §1/§2, spec phase-d/24 `tasks/03`)

Two additive, nullable columns on `runs` — same shape as `0047_dossier_work_request`'s
plain `ADD COLUMN` triple:

- `dossier_id` — the Feature Dossier this run was admitted against at Step 0
  (`agent-cli admit-packet --dossier-id`), or `NULL` for a run with no dossier
  (`change-impact` / `incident-learning` routinely have none) or one reported before
  this column existed.
- `packet_id`  — the single packet this run was admitted against
  (`agent-cli admit-packet --packet-id`), or `NULL` for the same reasons.

Nullable is the decision (ADR 0107 §2), not a convenience: reporting stays fail-open
(ADR 0044) and the dossier-less skills keep working exactly as before. **No backfill** —
a run reported before this task has no recorded admission and never will; inventing one
would be a fabricated join.

Revision ID: 0048_run_provenance
Revises: 0047_dossier_work_request
Create Date: 2026-09-07

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0048_run_provenance"
down_revision = "0047_dossier_work_request"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("dossier_id", sa.Text(), nullable=True))
    op.add_column("runs", sa.Column("packet_id", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch_op:
        batch_op.drop_column("packet_id")
        batch_op.drop_column("dossier_id")
