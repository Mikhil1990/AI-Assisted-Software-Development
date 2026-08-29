"""runs cost / token / prompt-version telemetry (phase-b/11 unit P6, task 01)

Four additive, nullable columns on `runs` — no FK, no CHECK, no backfill, no non-NULL
default (VD1 / ADR 0046 §4). A run written before this migration, or by an engine that
supplies nothing (legacy → `cost_usd` NULL; native → all four NULL), leaves them NULL.
A consumer reads `cost_usd IS NULL` as "not captured", never "$0".

  - `cost_usd`       REAL / DOUBLE PRECISION — SDK-engine only (ResultMessage.total_cost_usd)
  - `input_tokens`   INTEGER — SDK + legacy engines
  - `output_tokens`  INTEGER — SDK + legacy engines
  - `prompt_hash`    TEXT — `sha256:` + 16 hex chars of the effective prompt (task 02)

Plain `op.add_column` for the upgrade (matches `0005_actor_attribution`); the downgrade
drops inside `batch_alter_table` for SQLite.

Revision ID: 0016_run_cost_and_prompt_telemetry
Revises: 0015_approvals_assigned_to
Create Date: 2026-08-29

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0016_run_cost_and_prompt_telemetry"
down_revision = "0015_approvals_assigned_to"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("cost_usd", sa.Float(), nullable=True))
    op.add_column("runs", sa.Column("input_tokens", sa.Integer(), nullable=True))
    op.add_column("runs", sa.Column("output_tokens", sa.Integer(), nullable=True))
    op.add_column("runs", sa.Column("prompt_hash", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch_op:
        batch_op.drop_column("prompt_hash")
        batch_op.drop_column("output_tokens")
        batch_op.drop_column("input_tokens")
        batch_op.drop_column("cost_usd")
