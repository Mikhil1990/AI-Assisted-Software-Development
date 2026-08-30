"""recommendations — advice on a pending decision, distinct from an approval (unit S4, ADR 0062)

One row per recommendation. A recommendation is *input* attached to a pending
`approvals` row — authored by any org member, never a signature, and never read by the
gate-resolution path ([ADR 0037](../../../docs/decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md),
[ADR 0062](../../../docs/decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md)).

- **Not** an `approvals` row and **not** an `approvals.type`: an approvals row can close a
  gate, and every query that resolves a gate scans `approvals`. A recommendation must be
  structurally incapable of satisfying a gate, so it lives in its own table (ADR 0062 §1).
- `approval_id` is FK-shaped (matches `approvals.id`); no ON DELETE cascade, consistent
  with the rest of this schema.
- `tenant_id` denormalised from the approval's org so `list`/authz never needs a join.

Additive only: no change to `approvals`, `dossiers`, or `claims_json`.

Revision ID: 0021_recommendations
Revises: 0020_dossier_persona_delegations
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0021_recommendations"
down_revision = "0020_dossier_persona_delegations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recommendations",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("approval_id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("author_user_id", sa.Text(), nullable=False),
        sa.Column("author_email", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_recommendations"),
    )
    op.create_index(
        "ix_recommendations_approval_id", "recommendations", ["approval_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_recommendations_approval_id", table_name="recommendations")
    op.drop_table("recommendations")
