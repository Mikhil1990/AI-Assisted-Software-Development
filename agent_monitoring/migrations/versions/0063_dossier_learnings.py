"""dossier_learnings — the request's append-only learning ledger (ADR 0189 §1)

One row per thing a decision said that a later step, a planning re-run or the build should
carry: a send-back reason, a rejection reason, approve-with-conditions text, or a promoted
recommendation. Append-only by construction — no UPDATE or DELETE helper exists; a later
decision that changes the picture writes a new row. `origin_id` is a reference to the
approvals / recommendations / dossier row it came from, never prose (ADR 0024). Additive, so
downgrade just drops the table.

Revision ID: 0063_dossier_learnings
Revises: 0062_dossier_title
Create Date: 2026-09-22

"""
from alembic import op
import sqlalchemy as sa

revision = "0063_dossier_learnings"
down_revision = "0062_dossier_title"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dossier_learnings",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("origin_kind", sa.Text(), nullable=False),
        sa.Column("origin_type", sa.Text(), nullable=False),
        sa.Column("origin_id", sa.Text(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("author_persona", sa.Text(), nullable=True),
        sa.Column("author_user_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("visibility", sa.Text(), nullable=False, server_default="org"),
    )
    op.create_index("idx_dossier_learnings_dossier", "dossier_learnings", ["tenant_id", "dossier_id"])


def downgrade() -> None:
    op.drop_index("idx_dossier_learnings_dossier", table_name="dossier_learnings")
    op.drop_table("dossier_learnings")
