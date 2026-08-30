"""section_correspondence_edges — the stored section↔artifact realization link (unit D2)

One row per (agent-derived arc42 baseline section, code artifact that realizes it) for a
repo connection. Written in the runtime as a byproduct of baseline derivation
(spec phase-d/11, VD1–VD7), ingested on the same `POST /api/baseline/sections` call that
carries the section text, queryable in both directions from the stored edge.

`source` is `structural` (the deterministic input-document artifacts — the authoritative
spine) or `llm` (the `BaselineDeriver`'s `realized_by` enrichment, filtered to the
input-document candidate files). Edges are a projection — losing the table is not a
data-loss event (phase-c/01 posture); they are replaced wholesale per non-no-op
re-derivation and are **not** versioned (VD6).

Additive only: no change to `baseline_sections`, `approvals`, `dossiers`, or any existing
table.

Revision ID: 0024_section_correspondence_edges
Revises: 0023_org_personas
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

revision = "0024_section_correspondence_edges"
down_revision = "0023_org_personas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "section_correspondence_edges",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("arc42_section", sa.Text(), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "repo_connection_id",
            "arc42_section",
            "artifact_path",
            "source",
            name="uq_section_correspondence_edge",
        ),
    )
    op.create_index(
        "idx_section_correspondence_tenant", "section_correspondence_edges", ["tenant_id"]
    )
    op.create_index(
        "idx_section_correspondence_repo_connection",
        "section_correspondence_edges",
        ["repo_connection_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_section_correspondence_repo_connection",
        table_name="section_correspondence_edges",
    )
    op.drop_index(
        "idx_section_correspondence_tenant", table_name="section_correspondence_edges"
    )
    op.drop_table("section_correspondence_edges")
