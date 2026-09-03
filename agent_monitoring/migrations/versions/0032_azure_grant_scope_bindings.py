"""org_cloud_grants — the Azure grant's scope bindings (unit R12, ADR 0080, spec
phase-b/30 `tasks/04`)

`0031` gave the azure grant a tenant and a consent status, which is enough to *mint a
token* in the customer's tenant but not enough to *read anything with it*. An ARM read
needs a subscription and a resource group; a Log Analytics read needs a workspace. Without
them `tasks/04`'s validator has no scope to probe and the consent artifact has nothing to
interpolate into `--scope`, so it could only ever emit placeholders.

These three columns are the Azure equivalent of `aws_role_arn` and
`gcp_workload_identity_provider` / `gcp_service_account_email`: **values the customer's own
admin pastes back** after running the artifact in their own console. They are references
and identifiers only — the no-credential rule `0031`'s docstring states is unchanged and
still holds, on every cloud. A subscription GUID is not a secret; it authorizes nothing
without the consent and role assignments that live in the customer's tenant.

All three are nullable, and all three are NULL until the admin pastes them back: a grant
sits `pending` until a live validate passes (VD4), and a half-configured grant must fail
legibly rather than be un-representable.

Why on `org_cloud_grants` rather than `org_runtime_config`: the same VD1 reasoning that
put the table there in the first place. `upsert_org_runtime_config` is a documented
full-replace upsert, so a partial write from the settings panel would silently clobber
these; and a subscription scoped to *this grant* is grant lifecycle state, not static
routing. `TenantEnvironment.azure` keeps carrying the deployment's own subscription for the
existing `ClientSecretCredential` path — a different subscription, belonging to a different
party, and deliberately not conflated with this one.

Revision ID: 0032_azure_grant_scope_bindings
Revises: 0031_org_cloud_grants
Create Date: 2026-09-03

"""
from alembic import op
import sqlalchemy as sa

revision = "0032_azure_grant_scope_bindings"
down_revision = "0031_org_cloud_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # References the customer pastes back, never a credential. `infra_read` reads against
    # the subscription+resource group; `observability_read` against the workspace.
    op.add_column(
        "org_cloud_grants", sa.Column("azure_subscription_id", sa.Text(), nullable=True)
    )
    op.add_column(
        "org_cloud_grants", sa.Column("azure_resource_group", sa.Text(), nullable=True)
    )
    op.add_column(
        "org_cloud_grants",
        sa.Column("azure_log_analytics_workspace_id", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("org_cloud_grants", "azure_log_analytics_workspace_id")
    op.drop_column("org_cloud_grants", "azure_resource_group")
    op.drop_column("org_cloud_grants", "azure_subscription_id")
