"""section_code_checked_at — each brain section stores when it was last checked against code
(ADR 0253 §5; spec phase-b/95 VD5).

One nullable text column on `baseline_sections`, an ISO-8601 UTC time. Metadata only: it is
set by `set_section_code_checked_at`, never by the section upsert, so it never moves
`version`, `content_hash`, `status`, `ratified_*` or `updated_at`. A row that predates this
migration keeps `NULL` ("Never checked against code") — no backfill. `batch_alter_table` is
the one code path for both backends.

Revision ID: 0072_section_code_checked_at
Revises: 0071_drop_section_claim_checks
Create Date: 2026-10-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0072_section_code_checked_at"
down_revision = "0071_drop_section_claim_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("baseline_sections") as batch_op:
        batch_op.add_column(sa.Column("code_checked_at", sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table("baseline_sections") as batch_op:
        batch_op.drop_column("code_checked_at")
