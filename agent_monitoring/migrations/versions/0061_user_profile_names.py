"""users: first_name / last_name / job_title added, display_name dropped (ADR 0181 §6)

The display name is derived (`trim(first_name + " " + last_name)`), never stored, so the
old `users.display_name` — only ever an uneditable Auth0 seed — goes. No backfill: the new
columns are seeded from Auth0's given_name/family_name at first sign-in only. `batch_alter_table`
is the one code path for both backends (a table rebuild on SQLite, plain ALTER on Postgres).

Revision ID: 0061_user_profile_names
Revises: 0060_incident_and_signal_records
Create Date: 2026-09-20

"""
from alembic import op
import sqlalchemy as sa

revision = "0061_user_profile_names"
down_revision = "0060_incident_and_signal_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("first_name", sa.Text()))
        batch_op.add_column(sa.Column("last_name", sa.Text()))
        batch_op.add_column(sa.Column("job_title", sa.Text()))
        batch_op.drop_column("display_name")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("display_name", sa.Text()))
        batch_op.drop_column("job_title")
        batch_op.drop_column("last_name")
        batch_op.drop_column("first_name")
