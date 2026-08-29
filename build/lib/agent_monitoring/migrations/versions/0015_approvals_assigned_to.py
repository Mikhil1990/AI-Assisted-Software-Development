"""approvals.assigned_to — per-person approval queue (phase-b/14 unit S2, task 01)

One additive, nullable `approvals.assigned_to` column (free text, no FK — matches the
existing `resolved_by` pattern in `approval-model.md`'s schema table). Populated only
for the three dossier persona-gate types (`feature_scope`, `feature_spec`,
`test_coverage`) from the dossier's `claims_json` map, at gate-creation time and
backfilled on `POST /api/dossiers/{id}/claim` (ADR 0035 / VD1–VD2). Every other
`approvals.type` stays `NULL`.

Plain `ADD COLUMN` on both dialects — no `CHECK`, no SQLite table-recreate (unlike
`0014`, there is no constraint to enforce). No backfill.

Revision ID: 0015_approvals_assigned_to
Revises: 0014_org_member_roles
Create Date: 2026-08-29

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0015_approvals_assigned_to"
down_revision = "0014_org_member_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approvals", sa.Column("assigned_to", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("assigned_to")
