"""approvals staleness — a ratification goes stale when its section moves (unit D3)

Four additive columns on `approvals`, set only for `section_ratification` gates
(spec phase-d/12, VD3/VD4):

- `section_text_snapshot`   — the section body as signed (set on approve)
- `section_snapshot_version`— the `version` signed against (self-contained record)
- `stale`                   — `0`/`1`, monotonic: set `1` by `recompute_section_staleness`
  and by nothing else, ever (ADR 0039 — nothing quietly clears a decision)
- `stale_against_version`   — the section `version` that staled this row

No new table. No change to `baseline_sections`, `section_correspondence_edges`,
`dossiers`. Plain `ADD COLUMN` on both dialects (the `0015`/`0022` pattern), no backfill.

Revision ID: 0025_approval_staleness
Revises: 0024_section_correspondence_edges
Create Date: 2026-08-30

"""
from alembic import op
import sqlalchemy as sa

revision = "0025_approval_staleness"
down_revision = "0024_section_correspondence_edges"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("approvals", sa.Column("section_text_snapshot", sa.Text(), nullable=True))
    op.add_column("approvals", sa.Column("section_snapshot_version", sa.Integer(), nullable=True))
    op.add_column(
        "approvals", sa.Column("stale", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("approvals", sa.Column("stale_against_version", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("stale_against_version")
        batch_op.drop_column("stale")
        batch_op.drop_column("section_snapshot_version")
        batch_op.drop_column("section_text_snapshot")
