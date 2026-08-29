"""baseline_sections.input_digest — the input-gate for derivation (unit D1, ADR 0048)

`input_digest` is `sha256(canonical_json(input_document) + "\\n" + prompt_version)` — the
deterministic identity of *what an LLM draft was produced from*. The runtime skips the
LLM pass on a `GET /api/baseline/sections/digest` match; `upsert_baseline_section` no-ops
on a stored-digest match (no version bump, any text). A null digest means "derived before
gating existed" and falls through to the content-hash rule (ADR 0047 §2).

Additive only, nullable, no backfill. `0017` shipped the table without this column.

Revision ID: 0018_baseline_section_input_digest
Revises: 0017_baseline_sections
Create Date: 2026-08-29

"""
from alembic import op
import sqlalchemy as sa

revision = "0018_baseline_section_input_digest"
down_revision = "0017_baseline_sections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "baseline_sections",
        sa.Column("input_digest", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("baseline_sections", "input_digest")
