"""incident_records + signal_records — the incident log and the known-noise memory (ADR 0174 §10)

`incident_records` is a plain, tenant-scoped log written only by a person pressing "Record
incident" — never by a digest run. `signal_records` is the one cross-run memory `logdigest`
keeps: one row per (product, signature), upserted by every run that shows a signature, its
human states (`known`, `fixed`) moved only by the marking route. Both are additive, so
downgrade just drops them.

Revision ID: 0060_incident_and_signal_records
Revises: 0059_drop_doc_selection_orders
Create Date: 2026-09-19

"""
from alembic import op
import sqlalchemy as sa

revision = "0060_incident_and_signal_records"
down_revision = "0059_drop_doc_selection_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "incident_records",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("incident_date", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=True),
        sa.Column("files_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("fix_reference", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False, server_default="app"),
        sa.Column("body_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index("idx_incident_records_product", "incident_records", ["tenant_id", "product_id"])

    op.create_table(
        "signal_records",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("signature_hash", sa.Text(), nullable=False),
        sa.Column("masked_template", sa.Text(), nullable=False),
        sa.Column("service", sa.Text(), nullable=True),
        sa.Column("exception_type", sa.Text(), nullable=True),
        sa.Column("top_frame", sa.Text(), nullable=True),
        sa.Column("state", sa.Text(), nullable=False, server_default="shown"),
        sa.Column("first_seen", sa.Text(), nullable=False),
        sa.Column("last_seen", sa.Text(), nullable=False),
        sa.Column("last_shown_at", sa.Text(), nullable=True),
        sa.Column("marked_by", sa.Text(), nullable=True),
        sa.Column("fixed_reference", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("tenant_id", "product_id", "signature_hash", name="uq_signal_records_signature"),
    )


def downgrade() -> None:
    op.drop_table("signal_records")
    op.drop_index("idx_incident_records_product", table_name="incident_records")
    op.drop_table("incident_records")
