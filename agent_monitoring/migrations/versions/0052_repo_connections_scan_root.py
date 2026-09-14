"""repo_connections.scan_root — the scan root is a per-connection property (G6 Layer 2)

One additive column, `NOT NULL DEFAULT 'src'` — the same default `enqueue_reindex_job` and
`local_onboard_command` hardcoded before this migration, so no existing row's behaviour
changes on upgrade. Settable from the connect form / checklist ("where does your code
live?"), plain-language per ADR 0045.

Correction to the original G6 write-up: `scan_root` is passed through to
`codebase_map_project.generate_map_file`'s `root` argument, but `build_map` never filters
by it — indexing always covers the whole checkout. This column is honest per-connection
metadata (shown back to the admin, carried in the enqueued job argv and the local command)
but does not currently scope what gets indexed; the G6 Part 1 empty-map warning/error is a
genuinely-empty-repo signal, not a scan-root-mismatch fix.

Revision ID: 0052_repo_connections_scan_root
Revises: 0051_repo_github_installation_id
Create Date: 2026-09-15

"""
from alembic import op
import sqlalchemy as sa

revision = "0052_repo_connections_scan_root"
down_revision = "0051_repo_github_installation_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "repo_connections",
        sa.Column("scan_root", sa.Text(), nullable=False, server_default="src"),
    )


def downgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("scan_root")
