"""org_cloud_grants — a customer's federated, read-only grant into their own cloud
(unit R12, ADR 0078 + ADR 0080, spec phase-b/30 VD1)

One row per `(org_id, cloud)`. The record of a trust relationship the **customer** created
in their **own** Azure / AWS / GCP account, against an identity anchor we operate.

**No column holds a credential, on any cloud** — the same ADR 0015 rule
`0026_org_runtime_config`'s binding columns carry, but stronger: under ADR 0078 there is no
customer credential in existence to store. Every cloud call runs on a token minted at use
time by `agent_core/cloud_credentials.py` and expiring within the hour. The per-cloud
columns here (`aws_role_arn`, `gcp_workload_identity_provider`, `gcp_service_account_email`,
`azure_tenant_id`, `azure_consent_status`) are **references and identifiers only**.

`audience` / `external_id` are opaque, minted server-side from a CSPRNG at creation, and
never derived from `org_id` or anything else guessable — a predictable external id reopens
the confused-deputy problem they exist to close (VD6).

**Both are nullable, and both are NULL for an azure grant** (VD6a, ADR 0080 §3). This is
not laxness: an Entra managed-identity federated identity credential takes Entra's own
issuer, a `subject` that *must* be the managed identity's Object (Principal) ID GUID, and
the fixed audience `api://AzureADTokenExchange`; wildcards are rejected in every field. So
the Azure trust can carry **no per-org claim at all**, and storing a minted-but-inert value
would leave a security-shaped column that does nothing — which a later reader would mistake
for a control. Azure isolation is instead the customer's tenant boundary, their Global
Admin's consent, and their own role assignments.

`status` moves `pending → active｜invalid → revoked`. Only a passing
`POST /api/orgs/{id}/cloud-grants/{cloud}/validate` sets `active` — never an admin's claim
that they consented, and never a scheduled sweep (VD4: validation is at connect and on
first use per run; a periodic re-check is the poller ADR 0068 forbids).

A new table rather than columns on `org_runtime_config` (VD1): `upsert_org_runtime_config`
is a documented full-replace upsert, so a partial write from the settings panel would
silently clobber grant fields; a grant has a lifecycle a static routing row has no concept
of; and columns would force one cloud per org, against ADR 0036.

Revision ID: 0031_org_cloud_grants
Revises: 0030_audit_reports_repo_connection
Create Date: 2026-09-03

"""
from alembic import op
import sqlalchemy as sa

revision = "0031_org_cloud_grants"
down_revision = "0030_audit_reports_repo_connection"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_cloud_grants",
        sa.Column("org_id", sa.Text(), nullable=False),
        sa.Column("cloud", sa.Text(), nullable=False),
        # Opaque, CSPRNG-minted, per-grant. NULL for azure (VD6a) — see the docstring.
        sa.Column("audience", sa.Text(), nullable=True),
        sa.Column("external_id", sa.Text(), nullable=True),
        # Comma-separated subset of infra_read / observability_read / pipeline_read.
        # pipeline_read is AWS-only (ADR 0078 §5) — enforced in the API write path.
        sa.Column("feature_scopes", sa.Text(), nullable=False, server_default=""),
        # Per-cloud binding REFERENCES. Never a credential.
        sa.Column("aws_role_arn", sa.Text(), nullable=True),
        sa.Column("gcp_workload_identity_provider", sa.Text(), nullable=True),
        sa.Column("gcp_service_account_email", sa.Text(), nullable=True),
        sa.Column("azure_tenant_id", sa.Text(), nullable=True),
        sa.Column("azure_consent_status", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("last_validated_at", sa.Text(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("updated_by", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("org_id", "cloud", name="pk_org_cloud_grants"),
        sa.CheckConstraint(
            "cloud IN ('azure', 'aws', 'gcp')",
            name="ck_org_cloud_grants_cloud",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'invalid', 'revoked')",
            name="ck_org_cloud_grants_status",
        ),
    )
    # Unique where present: two orgs must never share an audience, but every azure grant
    # legitimately has NULL (both backends treat NULLs as distinct in a unique index).
    op.create_index(
        "ix_org_cloud_grants_audience",
        "org_cloud_grants",
        ["audience"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_org_cloud_grants_audience", table_name="org_cloud_grants")
    op.drop_table("org_cloud_grants")
