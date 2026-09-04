"""model_pass_telemetry — prompt-version and cost telemetry for a model pass that runs
outside a `runs` record (unit R15, spec phase-b/33 `tasks/01`, ADR 0083 §Consequences /
Review Note 10)

Unit P6 (`phase-b/11`) gave every agent's model call prompt-version and cost telemetry,
keyed on the `runs` table. The connector remediation pass (ADR 0083) is the first model
call reachable from the hosted platform, and it runs at connect time — frequently with no
repository, no runtime and no `runs` row to hang telemetry off. Emitting nothing would be a
silent regression against P6, so this is where that telemetry lands instead: one append-only
row per completed pass.

The pass in `agent_core/` never touches this table — it returns its usage receipt and
`agent_monitoring/api.py` writes the row, exactly as the pass returns a validation outcome
and the route persists it (ADR 0083 §2: the pass holds no database handle). Column names
here are deliberately generic — `pass_version` / `pass_hash`, not `prompt_*` — so
`agent_monitoring/` carries no model-pass vocabulary beyond "a pass ran, here is its cost".

One row per pass, never updated. `pass_kind` is `'connector_remediation'` today; the column
exists so a second non-run model pass has a home without another migration. `disposition` is
one of `kb_hit` / `model_proposal` / `failed_open` / `unclassified` — the shape of the
answer the pass produced. Every metric column is nullable: a knowledge-base hit with no
model call has no tokens and no cost, exactly as P6's `runs` columns are `NULL` (never `0`)
when a call was not made.

Deliberately **not** folded into `runs`: ADR 0083 states the pass is not an agent and has no
run history, and promoting it later "would give it run history and cost telemetry for free"
— which only reads as a benefit if it does not have them now. `GET /api/stats` is not
touched by this task; aggregating pass cost alongside run cost is a later, additive step.

Additive only: no change to any existing table.

Revision ID: 0036_model_pass_telemetry
Revises: 0035_cloud_grant_delegation
Create Date: 2026-09-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0036_model_pass_telemetry"
down_revision = "0035_cloud_grant_delegation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_pass_telemetry",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=True),
        sa.Column("pass_kind", sa.Text(), nullable=False),
        sa.Column("cloud", sa.Text(), nullable=True),
        sa.Column("failure_class", sa.Text(), nullable=True),
        sa.Column("disposition", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("pass_version", sa.Text(), nullable=True),
        sa.Column("pass_hash", sa.Text(), nullable=True),
        sa.Column("kb_version", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index(
        "idx_model_pass_telemetry_tenant", "model_pass_telemetry", ["tenant_id"]
    )


def downgrade() -> None:
    op.drop_index("idx_model_pass_telemetry_tenant", table_name="model_pass_telemetry")
    op.drop_table("model_pass_telemetry")
