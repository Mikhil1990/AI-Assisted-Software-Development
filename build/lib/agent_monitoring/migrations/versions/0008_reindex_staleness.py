"""Webhook re-index + staleness tracking on repo_connections (Phase D spec 06, task 02, Steps 8-9)

Two additive, nullable text (ISO-8601) columns, per D6's "re-index on webhook push, plus
manual — no scheduled cron" policy and this task's "no new scoring mechanism" instruction
for the staleness indicator:

- `last_push_seen_at`: stamped by `GitHubWebhookHandler` whenever a push event arrives for
  a repo matching this connection's `remote_url`, regardless of whether the resulting
  reindex job has finished yet.
- `last_reindexed_at`: stamped once a reindex (`agent-cli onboard-repo`, whether triggered
  by the checklist, `POST .../reindex`, or a webhook push) actually succeeds. Deliberately
  a new column rather than reusing `last_verified_at`, which create_repo_connection already
  writes NULL into at creation and no other code path touches — repurposing it would
  conflate "connection verified at creation" with "map reindexed," two different facts.

Staleness is then just `last_push_seen_at is not null and (last_reindexed_at is null or
last_push_seen_at > last_reindexed_at)` — computed in `agent_monitoring/api.py`, not stored.

Revision ID: 0008_reindex_staleness
Revises: 0007_dossier_persona_gates
Create Date: 2026-08-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0008_reindex_staleness"
down_revision = "0007_dossier_persona_gates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repo_connections", sa.Column("last_push_seen_at", sa.Text(), nullable=True))
    op.add_column("repo_connections", sa.Column("last_reindexed_at", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("last_reindexed_at")
        batch_op.drop_column("last_push_seen_at")
