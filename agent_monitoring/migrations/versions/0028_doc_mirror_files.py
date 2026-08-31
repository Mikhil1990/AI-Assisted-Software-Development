"""doc_mirror_files — the verbatim documentation mirror (unit D7, ADR 0075)

One row per (repo connection, documentation file path). Populated from the runtime's
already-cloned/checked-out tree (`tasks/02` — not built by this migration) and reported
through the same PAT-authenticated ingest pattern `baseline_sections` uses (ADR 0044
style). `text` is the customer's file content, byte-verbatim modulo line-ending
normalization — never derived, never summarized (ADR 0075 Decision 1).

Deliberately **not** `baseline_sections`: no `status`, no `ratified_*` columns, no
`arc42_section` — none of `baseline_sections`' ratification/write-guard machinery applies
to arbitrary customer markdown (ADR 0075 Decision 2). Only the current text is kept, no
version history (ADR 0075 Decision 3) — an upsert overwrites `text`/`content_hash` in
place, the same shape `upsert_baseline_section` already uses.

Additive only: no change to `baseline_sections`, `repo_connections`, `approvals`, or any
existing table.

Revision ID: 0028_doc_mirror_files
Revises: 0027_repo_execution_mode
Create Date: 2026-09-01

"""
from alembic import op
import sqlalchemy as sa

revision = "0028_doc_mirror_files"
down_revision = "0027_repo_execution_mode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "doc_mirror_files",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("produced_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("repo_connection_id", "file_path", name="uq_doc_mirror_file_connection"),
    )
    op.create_index("idx_doc_mirror_files_tenant", "doc_mirror_files", ["tenant_id"])
    op.create_index(
        "idx_doc_mirror_files_repo_connection", "doc_mirror_files", ["repo_connection_id"]
    )


def downgrade() -> None:
    op.drop_index("idx_doc_mirror_files_repo_connection", table_name="doc_mirror_files")
    op.drop_index("idx_doc_mirror_files_tenant", table_name="doc_mirror_files")
    op.drop_table("doc_mirror_files")
