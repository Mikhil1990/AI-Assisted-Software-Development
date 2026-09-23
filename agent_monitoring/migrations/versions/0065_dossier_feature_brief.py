"""dossiers: feature_brief_json added — the living, dossier-scoped context document
every human gate reads (unit U15, ADR 0194 §1).

One nullable JSON column, drafted at intake by widening the persona pass's own call and
appended by later gates (ADR 0195). Nullable: a row that predates this migration keeps
`NULL` forever — no backfill (the `title`/`work_kind` precedent). Not a table, not a
packet (ADR 0194 §1) — one reader scope, in-place JSON state, the `claims_json`/
`sections_json` shape. `batch_alter_table` is the one code path for both backends.

Revision ID: 0065_dossier_feature_brief
Revises: 0064_internal_service_credentials
Create Date: 2026-09-23

"""
from alembic import op
import sqlalchemy as sa

revision = "0065_dossier_feature_brief"
down_revision = "0064_internal_service_credentials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.add_column(sa.Column("feature_brief_json", sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.drop_column("feature_brief_json")
