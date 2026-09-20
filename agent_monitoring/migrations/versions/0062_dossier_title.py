"""dossiers: title added — the request's short system-written heading (ADR 0183)

`<Kind>: <few words>`, stored at intake as a deterministic fallback and replaced once by the
`open-dossier` job's fail-open LLM pass. Nullable: a row that predates this migration keeps
`NULL` and reads through the derived fallback forever — no backfill (ADR 0183 §4).
`batch_alter_table` is the one code path for both backends.

Revision ID: 0062_dossier_title
Revises: 0061_user_profile_names
Create Date: 2026-09-21

"""
from alembic import op
import sqlalchemy as sa

revision = "0062_dossier_title"
down_revision = "0061_user_profile_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.add_column(sa.Column("title", sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.drop_column("title")
