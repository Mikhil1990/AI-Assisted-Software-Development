"""internal_service_credentials — the hosted worker's platform-minted admission
credential, one per org, never a person's PAT (unit R21, ADR 0191).

A new token class in its own table, never a row in `api_tokens` and never a synthetic
`users` row (ADR 0191 §1). `token_hash` (sha256, the existing `auth.hash_api_token`)
serves the unchanged bearer-lookup verification `get_identity` uses; `token_encrypted`
(Fernet, server-side key) is the retrievable-at-rest plaintext the orchestrator injects
per job at dispatch (ADR 0191 §2). One live, non-revoked row per `org_id` at a time — rotation revokes the old row
immediately, no grace window (ADR 0191 §3), so `org_id` is **not** a unique column
(a revoked row keeps its `org_id` for the audit trail; only `auth.resolve_internal_credential`'s
revoke-then-insert ordering keeps at most one non-revoked row live). Additive, so
downgrade just drops the table.

Revision ID: 0064_internal_service_credentials
Revises: 0063_dossier_learnings
Create Date: 2026-09-22

"""
from alembic import op
import sqlalchemy as sa

revision = "0064_internal_service_credentials"
down_revision = "0063_dossier_learnings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "internal_service_credentials",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("org_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("token_encrypted", sa.Text(), nullable=False),
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("rotated_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("revoked_at", sa.Text(), nullable=True),
    )
    op.create_index("idx_internal_service_credentials_org", "internal_service_credentials", ["org_id"])


def downgrade() -> None:
    op.drop_index("idx_internal_service_credentials_org", table_name="internal_service_credentials")
    op.drop_table("internal_service_credentials")
