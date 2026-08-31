"""repo_connections.execution_mode — local-first onboarding (unit X3, ADR 0070 §4)

One additive column. `'local'` (the default) means the execution runtime on the
customer's own machine or CI clones and indexes the repo and reports results back over
HTTP; `'hosted'` means the hosted job worker does it (the pre-X3 behaviour), and is an
explicit per-connection opt-in subject to ADR 0070 §5.

The two values are enforced in the API write path (`_validate_execution_mode`), not the
schema — the same choice `0026_org_runtime_config` made for `cloud_provider`, and it keeps
this a plain `ADD COLUMN` on both dialects with no SQLite table rebuild.

Backfill rule (spec phase-b/29 `tasks/03` Before-you-start #2): an existing row is set to
`'hosted'` **iff it has already completed at least one hosted onboard** — detected by
`last_reindexed_at IS NOT NULL`, which only `cmd_onboard_repo` on success stamps. Every
other row (never onboarded, or onboard failed) defaults to `'local'`, so a working
customer is not silently switched but a not-yet-started one gets the new default.

Revision ID: 0027_repo_execution_mode
Revises: 0026_org_runtime_config
Create Date: 2026-09-01

"""
from alembic import op
import sqlalchemy as sa

revision = "0027_repo_execution_mode"
down_revision = "0026_org_runtime_config"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "repo_connections",
        sa.Column("execution_mode", sa.Text(), nullable=False, server_default="local"),
    )
    op.execute(
        "UPDATE repo_connections SET execution_mode = 'hosted' "
        "WHERE last_reindexed_at IS NOT NULL"
    )


def downgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("execution_mode")
