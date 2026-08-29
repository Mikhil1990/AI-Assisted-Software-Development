"""sessions.dossier_id + sessions.input_digest — bind a session to a Feature Dossier
(Phase D spec 09 unit P5, task 03, ADR 0049)

- `dossier_id` (nullable, unique via `idx_sessions_dossier_id`): the Feature Dossier a
  session is bound 1:1 to (D7). A session opens in `api_open_dossier` alongside
  `create_dossier` and closes on the dossier's closing go/no-go gate. Nullable because
  `tasks/01`/`tasks/02` sessions (test-only, or the standalone `POST /api/sessions`
  path) predate the binding and fall through to Stage-1-only digest behaviour.
- `input_digest` (nullable): `"sha256:" + sha256(canonical_json(input_document) + "\\n"
  + prompt_version)` — the Stage-2 gate (D9). The `write-session-digest` job no-ops when
  the recomputed digest matches the stored one, so an unchanged re-run makes zero LLM
  calls. Null means "no Stage-2 draft yet" — the deterministic Stage-1 digest stands.

Additive only, no backfill. A UNIQUE *index* (not a table-level constraint) so both
SQLite and Postgres allow multiple NULLs while rejecting a duplicate dossier binding.

Revision ID: 0019_session_dossier_binding
Revises: 0018_baseline_section_input_digest
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0019_session_dossier_binding"
down_revision = "0018_baseline_section_input_digest"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("dossier_id", sa.Text(), nullable=True))
    op.add_column("sessions", sa.Column("input_digest", sa.Text(), nullable=True))
    op.create_index(
        "idx_sessions_dossier_id", "sessions", ["dossier_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index("idx_sessions_dossier_id", table_name="sessions")
    with op.batch_alter_table("sessions") as batch_op:
        batch_op.drop_column("input_digest")
        batch_op.drop_column("dossier_id")
