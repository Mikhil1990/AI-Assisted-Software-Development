"""org_runtime_config — the hosted-DB per-org runtime routing config (unit P7, ADR 0065)

One row per `org_id` (`org_id ≡ tenant_id`, ADR 0065 §1). Holds what the execution
runtime needs to route a job for a hosted org, captured in the onboarding UI by an org
admin (ADR 0045) instead of a hand-edited `config/tenants.json` entry:

- `deployment_model` — `A｜B｜A-prime`, default `B`.
- `cloud_provider` — `azure｜aws｜gcp`, nullable until the admin picks a target.
- the per-cloud secret-store binding **reference** — `key_vault_uri` /
  `secrets_manager_arn` / `secret_manager_project`. Exactly one is non-null and it
  matches `cloud_provider` (enforced in the API write path, not the schema). An
  ADR 0015 reference resolved by `agent_core/secrets.py::SecretResolver` at run time,
  **never** a plaintext credential.
- `github_installation_id` (nullable int), `ado_organization` / `ado_project` (nullable).

Deliberately **not** stored here: `codebase_map_uri` / `constitution_uri` — a hosted
org's artifacts come from the per-run cache (ADR 0015), keyed off the `repo_connections`
row, not a customer URL.

A new table rather than columns on `orgs` / `repo_connections` (task 01 shape choice,
default): it keeps the runtime-routing concern separate from the identity/onboarding
concern, matching how `repo_connections.cache_config` already isolates its own config.

task 02 adds `GET /api/orgs/{id}/runtime-config` and the `TenantRegistry` hosted source;
this migration only makes the store exist.

Revision ID: 0026_org_runtime_config
Revises: 0025_approval_staleness
Create Date: 2026-08-31

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0026_org_runtime_config"
down_revision = "0025_approval_staleness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_runtime_config",
        sa.Column("org_id", sa.Text(), nullable=False),
        sa.Column(
            "deployment_model",
            sa.Text(),
            nullable=False,
            server_default="B",
        ),
        sa.Column("cloud_provider", sa.Text(), nullable=True),
        sa.Column("key_vault_uri", sa.Text(), nullable=True),
        sa.Column("secrets_manager_arn", sa.Text(), nullable=True),
        sa.Column("secret_manager_project", sa.Text(), nullable=True),
        sa.Column("github_installation_id", sa.Integer(), nullable=True),
        sa.Column("ado_organization", sa.Text(), nullable=True),
        sa.Column("ado_project", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("updated_by", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("org_id", name="pk_org_runtime_config"),
        sa.CheckConstraint(
            "deployment_model IN ('A', 'B', 'A-prime')",
            name="ck_org_runtime_config_deployment_model",
        ),
        sa.CheckConstraint(
            "cloud_provider IS NULL OR cloud_provider IN ('azure', 'aws', 'gcp')",
            name="ck_org_runtime_config_cloud_provider",
        ),
    )


def downgrade() -> None:
    op.drop_table("org_runtime_config")
