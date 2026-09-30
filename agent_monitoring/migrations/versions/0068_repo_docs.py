"""repo_docs — the hosted per-repo document set about the code, and its link index
(ADR 0232 §1, ADR 0233 §1; spec phase-b/84 VD3).

Two new tables, no existing table altered. Additive, so downgrade drops both.

Revision ID: 0068_repo_docs
Revises: 0067_dossier_notes
Create Date: 2026-09-30

"""
from alembic import op
import sqlalchemy as sa

revision = "0068_repo_docs"
down_revision = "0067_dossier_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repo_docs_pages",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("page_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("folder_path", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("prior_summary", sa.Text(), nullable=True),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("commit_sha", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="current"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("repo_connection_id", "page_key", name="uq_repo_docs_pages_key"),
    )
    op.create_index("idx_repo_docs_pages_conn", "repo_docs_pages", ["tenant_id", "repo_connection_id"])
    op.create_table(
        "repo_docs_links",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("page_key", sa.Text(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("target_kind", sa.Text(), nullable=False),
        sa.Column("target_path", sa.Text(), nullable=False),
        sa.Column("target_name", sa.Text(), nullable=True),
        sa.Column("blob_sha", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("checked_at", sa.Text(), nullable=False),
    )
    op.create_index("idx_repo_docs_links_target", "repo_docs_links", ["repo_connection_id", "target_path"])


def downgrade() -> None:
    op.drop_index("idx_repo_docs_links_target", table_name="repo_docs_links")
    op.drop_table("repo_docs_links")
    op.drop_index("idx_repo_docs_pages_conn", table_name="repo_docs_pages")
    op.drop_table("repo_docs_pages")
