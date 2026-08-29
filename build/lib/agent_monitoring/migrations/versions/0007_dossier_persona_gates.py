"""Feature Dossier + persona-gated ratification (Phase D spec 06, task 02, D5, ADR 0022)

One additive, nullable `approvals.persona` column — narrows root decision R3 for the
dossier flow only (ADR 0022): `feature_scope`/`feature_spec`/`test_coverage` gate types
populate it, and the pre-existing `code_correction_pr` gate (spec 03's unlabeled Tech
Lead escalation, approval-model.md row 7) is labeled `tech_lead` going forward. Sections
11 (Change Impact/Incident Learning, Tech Lead) and 12 (Glossary, Domain Expert) are
ratified as a plain status flip, not a blocking `approvals` row (D5) — no schema needed
for those beyond `dossiers.sections_json`.

`dossiers` is a new, small table (not a `Section`/correspondence graph — D5 explicitly
excludes that fuller spec-ontology.md mechanism): one row per opened dossier, wrapping
the single `run_id` its Product Understanding/Change Impact/Incident Learning sequencing
job produces (`primary_run_id`), with `sections_json` holding the five fixed sections'
statuses (01/03/12/11/10) and `claims_json` the self-service persona claims (ADR 0022 —
no role/permission system, any org member can claim an open slot).

Revision ID: 0007_dossier_persona_gates
Revises: 0006_onboarding_state
Create Date: 2026-08-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0007_dossier_persona_gates"
down_revision = "0006_onboarding_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approvals", sa.Column("persona", sa.Text(), nullable=True))
    op.create_table(
        "dossiers",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("pr_url", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("primary_run_id", sa.Text(), sa.ForeignKey("runs.run_id"), nullable=True),
        sa.Column("sections_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("claims_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("opened_at", sa.Text(), nullable=False),
        sa.Column("closed_at", sa.Text(), nullable=True),
    )
    op.create_index("idx_dossiers_tenant", "dossiers", ["tenant_id"])
    op.create_index("idx_dossiers_repo_connection", "dossiers", ["repo_connection_id"])


def downgrade() -> None:
    op.drop_index("idx_dossiers_repo_connection", table_name="dossiers")
    op.drop_index("idx_dossiers_tenant", table_name="dossiers")
    op.drop_table("dossiers")
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("persona")
