"""dossier_persona_delegations — admin-enabled auto coverage (unit S6, ADR 0053 §2)

One row per `(dossier_id, persona)`: a standing delegation an org admin signs to turn a
persona slot to *auto* for one Feature Dossier. From then on a covered gate for that
persona is resolved from a model recommendation under this delegation — attributed to
`enabled_by` (ADR 0038 consequence 1).

- **Not** a `claims_json` sentinel (ADR 0053 §2 rejected alternative): every reader of
  `claims_json` expects a bare `user_id`, and `{persona: string}` cannot carry
  `enabled_at` / `model_ref`.
- `model_ref` nullable — `null` ⇒ the org's configured default model at decision time.
- Deleting the row (admin turns auto off) does **not** un-resolve past auto decisions
  (ADR 0053 §5–6); the durable record of a decision is the approval's `patch_data`.

Additive only: no change to `approvals`, `dossiers`, or `claims_json`.

Revision ID: 0020_dossier_persona_delegations
Revises: 0019_session_dossier_binding
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0020_dossier_persona_delegations"
down_revision = "0019_session_dossier_binding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dossier_persona_delegations",
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("persona", sa.Text(), nullable=False),
        sa.Column("enabled_by", sa.Text(), nullable=False),
        sa.Column("enabled_at", sa.Text(), nullable=False),
        sa.Column("model_ref", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("dossier_id", "persona", name="pk_dossier_persona_delegations"),
    )


def downgrade() -> None:
    op.drop_table("dossier_persona_delegations")
