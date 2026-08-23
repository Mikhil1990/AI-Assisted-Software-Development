"""tenant scoping: approvals.tenant_id, drop jobs.tenant_id's 'local' default, backfill

Creates the default org (id='local' — the only tenant_id value that has ever existed
pre-Phase-D, so orgs.id is set to match it exactly rather than introducing a mapping
table, per D8), adds approvals.tenant_id and backfills it from each approval's parent
run, and drops jobs.tenant_id's SQL-level default (the Python-level default on
create_job() is a separate, non-schema change — see agent_monitoring/db_sqlite.py and
db_postgres.py).

Revision ID: 0003_tenant_scoping_backfill
Revises: 0002_identity_tables
Create Date: 2026-08-23

"""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0003_tenant_scoping_backfill"
down_revision = "0002_identity_tables"
branch_labels = None
depends_on = None

_DEFAULT_ORG_ID = "local"


def upgrade() -> None:
    op.add_column("approvals", sa.Column("tenant_id", sa.Text()))

    bind = op.get_bind()
    now = datetime.now(timezone.utc).isoformat()
    bind.execute(
        sa.text("INSERT INTO orgs (id, name, created_at) VALUES (:id, :name, :created_at)"),
        {"id": _DEFAULT_ORG_ID, "name": "Local", "created_at": now},
    )

    # Backfill: each approval takes its parent run's tenant_id (a standard scalar
    # subquery, portable across SQLite and Postgres — no dialect branching needed). An
    # approval with no matching run (should not exist, but not guaranteed by a
    # constraint) falls back to the default org, since 'local' is the only tenant that
    # has ever existed pre-Phase-D.
    bind.execute(
        sa.text(
            "UPDATE approvals SET tenant_id = "
            "(SELECT tenant_id FROM runs WHERE runs.run_id = approvals.run_id) "
            "WHERE run_id IS NOT NULL"
        )
    )
    bind.execute(
        sa.text("UPDATE approvals SET tenant_id = :default_org WHERE tenant_id IS NULL"),
        {"default_org": _DEFAULT_ORG_ID},
    )

    with op.batch_alter_table("approvals") as batch_op:
        batch_op.alter_column("tenant_id", existing_type=sa.Text(), nullable=False)

    with op.batch_alter_table("jobs") as batch_op:
        batch_op.alter_column(
            "tenant_id", existing_type=sa.Text(), nullable=False, server_default=None
        )


def downgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.alter_column(
            "tenant_id", existing_type=sa.Text(), nullable=False, server_default=_DEFAULT_ORG_ID
        )

    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("tenant_id")

    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM orgs WHERE id = :id"), {"id": _DEFAULT_ORG_ID})
