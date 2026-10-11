"""repo_docs_choices — the repo-docs pages a planning run chose for one request, per repo
(ADR 0261 §5; spec phase-b/96 VD9).

One row per (org, dossier, repo connection): `chosen_json` is a list of `{key, reason,
version}`, `skipped_json` a list of keys, both in VD1's `<repo>:<page_key>` form. Written by
one atomic upsert on the unique key, so two runs at once cannot lose a write. Rows are
deleted with their repo connection (the disconnect cascade beside `repo_docs_pages`).

Revision ID: 0073_repo_docs_choices
Revises: 0072_section_code_checked_at
Create Date: 2026-10-12

"""
from alembic import op
import sqlalchemy as sa

revision = "0073_repo_docs_choices"
down_revision = "0072_section_code_checked_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repo_docs_choices",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("chosen_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("skipped_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "tenant_id", "dossier_id", "repo_connection_id", name="uq_repo_docs_choices_key"
        ),
    )
    op.create_index("idx_repo_docs_choices_dossier", "repo_docs_choices", ["tenant_id", "dossier_id"])


def downgrade() -> None:
    op.drop_index("idx_repo_docs_choices_dossier", table_name="repo_docs_choices")
    op.drop_table("repo_docs_choices")
