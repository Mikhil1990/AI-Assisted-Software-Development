"""Notification preferences + delivery ledger (Phase D spec 08, task 01, Steps 1)

Two new tables, additive only:

- `notification_preferences`: an explicit opt-in/frequency override per
  (user, org, event_type, channel). No row means "use the default" (D4: immediate for
  approvals, digest for everything else) — an empty table is a valid, working state, so
  there is no seeding step here.
- `notification_deliveries`: one row per attempted send, keyed by (run_id, user_id,
  channel) for the dedupe check in notifications.py (one run = one open notification per
  recipient, not one per approval). `external_ref` is carried for a future channel that
  needs a message/thread id to update in place (Slack, once D1's deferred interactivity
  work happens) — email in this spec's v1 scope does not populate it.

Recipients themselves need no new table: D5 (everyone in the org) resolves against the
existing `org_members`/`users` tables from migration 0002, and D3 resolves the per-user
email channel identity to the existing `users.email` column — no channel-identity mapping
table, per spec-plan.md's Verified Decisions.

Revision ID: 0009_notification_preferences
Revises: 0008_reindex_staleness
Create Date: 2026-08-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0009_notification_preferences"
down_revision = "0008_reindex_staleness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("org_id", sa.Text(), sa.ForeignKey("orgs.id"), primary_key=True),
        sa.Column("event_type", sa.Text(), primary_key=True),
        sa.Column("channel", sa.Text(), primary_key=True),
        sa.Column("frequency", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("approval_id", sa.Text(), sa.ForeignKey("approvals.id"), nullable=True),
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.run_id"), nullable=False),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("external_ref", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("sent_at", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("notification_deliveries")
    op.drop_table("notification_preferences")
