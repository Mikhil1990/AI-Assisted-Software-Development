"""Session entity + digest (Phase D spec 09, task 01, Steps 1)

Two new tables, additive only:

- `sessions`: an explicit, user-opened/closed grouping of runs (D1 — no inactivity
  timeout, no per-PR/branch auto-derivation). `digest_markdown` is the digest's source
  of record (D2); `digest_path` records where it was last materialized under
  `<repo>/session-digests/` for the docs bridge to index — a projection, not the
  source of truth. `reviewed_by`/`reviewed_at` stay null until a human reviews the
  digest (D3 — review is optional, not a gate: an unreviewed digest is still
  retrievable). `expires_at` backs D6 (expire after N months) — enforced at
  materialization time in docs_bridge.materialize_session_digests, not by deleting the
  row.
- `session_runs`: a run belongs to at most one session (enforced in
  agent_monitoring/db_sqlite.py::add_run_to_session / db_postgres.py, not by a DB
  constraint, since the same run legitimately has zero sessions until one claims it).

`opened_by` is free-text (a `users.id` for hosted/signed-in callers, or a label like
runs.initiated_by already uses) rather than a hard FK to `users` — same rationale as
migration 0005_actor_attribution: a hard FK would make an unattributed open impossible.

Revision ID: 0010_sessions
Revises: 0009_notification_preferences
Create Date: 2026-08-24

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0010_sessions"
down_revision = "0009_notification_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("org_id", sa.Text(), sa.ForeignKey("orgs.id"), nullable=False),
        sa.Column("repo", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("opened_by", sa.Text(), nullable=True),
        sa.Column("opened_at", sa.Text(), nullable=False),
        sa.Column("closed_at", sa.Text(), nullable=True),
        sa.Column("digest_markdown", sa.Text(), nullable=True),
        sa.Column("digest_path", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.Text(), nullable=True),
    )
    op.create_table(
        "session_runs",
        sa.Column("session_id", sa.Text(), sa.ForeignKey("sessions.id"), primary_key=True),
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.run_id"), primary_key=True),
    )
    op.create_index("idx_sessions_org", "sessions", ["org_id"])


def downgrade() -> None:
    op.drop_index("idx_sessions_org", table_name="sessions")
    op.drop_table("session_runs")
    op.drop_table("sessions")
