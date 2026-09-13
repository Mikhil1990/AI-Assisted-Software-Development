"""repo_connections.github_installation_id — the install belongs to the connection (unit X1, ADR 0127 §2)

One additive, nullable integer column, no server default. A GitHub App installation
belongs to one GitHub account or organization, and a VyomGrid org may connect repositories
from several; `org_runtime_config.github_installation_id` (`0026`) holds only one, so a
second one-click install would silently overwrite the first.

`NULL` means "this connection has no install of its own — use the org's", which is the
state every existing row is in. `agent_core/git_credentials.py::_github_adapter` prefers
this column and falls back to the org-level value, so no backfill is needed.

The only writer is the install callback (spec phase-b/38 `tasks/03`).

Revision ID: 0051_repo_github_installation_id
Revises: 0050_wiki_pages
Create Date: 2026-09-14

"""
from alembic import op
import sqlalchemy as sa

revision = "0051_repo_github_installation_id"
down_revision = "0050_wiki_pages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "repo_connections",
        sa.Column("github_installation_id", sa.BigInteger(), nullable=True),
    )


def downgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("github_installation_id")
