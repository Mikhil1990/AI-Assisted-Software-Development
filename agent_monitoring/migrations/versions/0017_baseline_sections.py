"""baseline_sections — the Baseline Object as versioned Section rows (unit D1, ADR 0047)

One row per arc42 section a *built* agent derives for a repo connection. Each row is
`observed` on derivation and carries its own monotonic integer `version`, bumped only
when `sha256(normalized_text)` changes (Verified Decision D2). A row moves to `ratified`
only through the `section_ratification` approval-resolve path (tasks/02) — this migration
just adds the table and its columns.

Additive only: no change to `approvals`, `dossiers`, or any existing table. The
`section_ratification` gate type is an app-level constant (no schema enforcement of the
`approvals.type` set today), so it is not added here.

Revision ID: 0017_baseline_sections
Revises: 0016_run_cost_and_prompt_telemetry
Create Date: 2026-08-29

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0017_baseline_sections"
# Rebased onto 0016 (phase-b/11 unit P6) — this file's task explicitly plans 0017 to
# follow P6's 0016; it was authored with a stale 0015 down_revision before 0016 landed.
down_revision = "0016_run_cost_and_prompt_telemetry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "baseline_sections",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("arc42_section", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="observed"),
        sa.Column("ratified_against_version", sa.Integer(), nullable=True),
        sa.Column("ratified_by", sa.Text(), nullable=True),
        sa.Column("ratified_at", sa.Text(), nullable=True),
        sa.Column("produced_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("repo_connection_id", "arc42_section", name="uq_baseline_section_connection"),
    )
    op.create_index("idx_baseline_sections_tenant", "baseline_sections", ["tenant_id"])
    op.create_index(
        "idx_baseline_sections_repo_connection", "baseline_sections", ["repo_connection_id"]
    )


def downgrade() -> None:
    op.drop_index("idx_baseline_sections_repo_connection", table_name="baseline_sections")
    op.drop_index("idx_baseline_sections_tenant", table_name="baseline_sections")
    op.drop_table("baseline_sections")
