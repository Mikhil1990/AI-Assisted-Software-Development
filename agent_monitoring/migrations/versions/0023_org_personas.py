"""org_personas — the org-scoped SRE/Ops approver slot (unit R7, ADR 0063)

One row per `(org_id, persona)`: an org admin's assignment of a person to an org-level
persona slot. `persona='sre_ops'` is the only value in v1 — the human approver on every
Track C `cloud_change` proposal gate (R7/R8/R9). A column, not a table-per-persona, so a
later "reliability lead" / "release manager" slot (ADR 0061's deferred fourth persona) is
a new allowed value, not a migration.

Distinct from `dossiers.claims_json` (per-dossier, ADR 0050) and
`dossier_persona_delegations` (per-dossier auto coverage, ADR 0053): a `cloud_change`
proposal has no dossier, so its approver cannot live on a dossier row.

- `assigned_by` / `assigned_at` — attribution, like a persona claim.
- Gate creation resolves `assigned_to` from this row; with no row it falls back to the
  earliest org admin (ADR 0045) with a substitute flag on the approval.

Additive only: no change to `approvals`, `dossiers`, `org_members`, or `claims_json`.
No backfill — v1 orgs have no SRE/Ops assignment until an admin makes one.

Revision ID: 0023_org_personas
Revises: 0022_approvals_urgency
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0023_org_personas"
down_revision = "0022_approvals_urgency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_personas",
        sa.Column("org_id", sa.Text(), nullable=False),
        sa.Column("persona", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("assigned_by", sa.Text(), nullable=True),
        sa.Column("assigned_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("org_id", "persona", name="pk_org_personas"),
    )


def downgrade() -> None:
    op.drop_table("org_personas")
