"""dossier_notes — request-scoped session notes, the local Claude Code session's voice on
the request page (ADR 0227).

Append-only in v1 (no edit, no delete). Display-only: nothing reads this table to decide a
gate, an approval or a sign-off. Additive, so downgrade just drops the table.

Revision ID: 0067_dossier_notes
Revises: 0066_activity_feed_indexes
Create Date: 2026-09-29

"""
from alembic import op
import sqlalchemy as sa

revision = "0067_dossier_notes"
down_revision = "0066_activity_feed_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dossier_notes",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("author_user_id", sa.Text(), nullable=True),
        sa.Column("author_email", sa.Text(), nullable=True),
        sa.Column("auth_source", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index("idx_dossier_notes_dossier", "dossier_notes", ["tenant_id", "dossier_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_dossier_notes_dossier", table_name="dossier_notes")
    op.drop_table("dossier_notes")
