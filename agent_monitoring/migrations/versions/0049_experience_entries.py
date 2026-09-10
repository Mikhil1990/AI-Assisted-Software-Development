"""experience_entries: the outcome half of a completed work execution — one row per
terminal dossier close, per `kill`, and per `recycle` (unit D18, ADR 0112 §2/§3, spec
phase-d/27 `tasks/01`)

One `create_table` in the `0044_packets_table` house style. This is the raw layer's
new *outcome* record — VD2: it is **not** a second digest and **not** a seventh packet
type; the narrative half stays in `sessions`, the six packet types stay frozen. It is
scoped by `tenant_id` and nothing else (VD1 — `org_id ≡ tenant_id`, no agent partition
column), and it carries **no signature column** (VD10 — a compiled skill is `observed`,
never signed).

**No column on any existing table, no backfill** — there is no historical experience and
inventing one would be fabricated evidence (`0048_run_provenance`'s stated reasoning,
reused).

Revision ID: 0049_experience_entries
Revises: 0048_run_provenance
Create Date: 2026-09-10

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0049_experience_entries"
down_revision = "0048_run_provenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "experience_entries",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),  # org_id ≡ tenant_id (VD12) — the only scope column
        sa.Column("dossier_id", sa.Text(), nullable=False),  # the completed execution
        sa.Column("work_kind", sa.Text(), nullable=False),  # copied from dossiers.work_kind at write time (VD4)
        sa.Column("event", sa.Text(), nullable=False),  # exactly one of closed | killed | recycled
        sa.Column("decision", sa.Text(), nullable=True),  # the approvals.decision verb that produced it, when there was one
        sa.Column("reason", sa.Text(), nullable=True),  # the reviewer's mandatory reason for killed / recycled
        sa.Column("conditions_json", sa.Text(), nullable=True),  # JSON array, from approvals.conditions
        sa.Column("payload_json", sa.Text(), nullable=False),  # JSON: the derived snapshot
        sa.Column("sequence", sa.Integer(), nullable=False),  # monotonic per (tenant_id, dossier_id)
        sa.Column("occurred_at", sa.Text(), nullable=False),  # ISO-8601 UTC
    )
    op.create_index(
        "idx_experience_entries_kind",
        "experience_entries",
        ["tenant_id", "work_kind", "occurred_at"],
    )
    op.create_index(
        "idx_experience_entries_dossier_seq",
        "experience_entries",
        ["tenant_id", "dossier_id", "sequence"],
    )


def downgrade() -> None:
    op.drop_index("idx_experience_entries_dossier_seq", table_name="experience_entries")
    op.drop_index("idx_experience_entries_kind", table_name="experience_entries")
    op.drop_table("experience_entries")
