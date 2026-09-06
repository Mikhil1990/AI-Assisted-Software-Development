"""feature_scores: the versioned, advisory RICE row (unit D12 tasks/03, ADR 0102 §4/§5)

One row per re-score, never updated in place — `UNIQUE(dossier_id, version)` and every
write is an `INSERT`. `reach`/`reach_source` are nullable: Reach is human-only (VD8,
Review Note 9) and starts empty, so `rice` is `NULL` until a human enters it.
`impact`/`confidence`/`effort` are agent-derived by default (`*_source='derived'`) and
independently human-editable (`*_source` flips to `'human'` only for the field actually
edited).

`risk_snapshot_json` carries the `BlastRadiusScore` dict Impact partly derived from, at
the version it was read — informational only, stored so the risk figure that was in
front of the human at that version stays reconstructable. It is **not** folded into
`rice` or any other numeric column (Review Note 8): the API always renders it as its own
object. `BlastRadiusScore` itself (`agent_core/context/context_bus.py`) is untouched.

Revision ID: 0046_feature_scores
Revises: 0045_approval_decision
Create Date: 2026-09-06

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0046_feature_scores"
down_revision = "0045_approval_decision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feature_scores",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("reach", sa.Integer(), nullable=True),
        sa.Column("impact", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("effort", sa.Integer(), nullable=False),
        sa.Column("rice", sa.Float(), nullable=True),
        sa.Column("reach_source", sa.Text(), nullable=True),
        sa.Column("impact_source", sa.Text(), nullable=False),
        sa.Column("confidence_source", sa.Text(), nullable=False),
        sa.Column("effort_source", sa.Text(), nullable=False),
        sa.Column("risk_snapshot_json", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("dossier_id", "version", name="uq_feature_score_version"),
    )
    op.create_index(
        "idx_feature_scores_dossier", "feature_scores", ["tenant_id", "dossier_id"]
    )


def downgrade() -> None:
    op.drop_index("idx_feature_scores_dossier", table_name="feature_scores")
    op.drop_table("feature_scores")
