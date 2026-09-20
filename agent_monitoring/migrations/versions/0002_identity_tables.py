"""identity tables: users, orgs, org_members, platform_roles, api_tokens, repo_connections

Phase D spec 01 (accounts, orgs & repo connections) — see
docs/constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md
§ Data Changes for the column rationale. (`users.display_name` here was replaced by
first_name/last_name/job_title in revision 0061.) No existing table is touched here; the
tenant-scoping columns and backfill are revision 0003.

Revision ID: 0002_identity_tables
Revises: 0001_baseline
Create Date: 2026-08-23

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0002_identity_tables"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("display_name", sa.Text()),
        sa.Column("oidc_subject", sa.Text(), unique=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "orgs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "org_members",
        sa.Column("org_id", sa.Text(), sa.ForeignKey("orgs.id"), primary_key=True),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        # No role column (D6) — every member has the same standing in v1.
    )
    op.create_table(
        # Reserved per ADR 0017 (Platform Admin boundary): a separate table from
        # org_members, written and read by nothing in v1. Platform access must never be
        # inferable from org membership, so a future platform-admin boundary is additive
        # rather than a retrofit. Do not delete this as dead schema.
        "platform_roles",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("role", sa.Text(), primary_key=True),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "api_tokens",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("org_id", sa.Text(), sa.ForeignKey("orgs.id"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("last_used_at", sa.Text()),
        sa.Column("expires_at", sa.Text()),
        sa.Column("revoked_at", sa.Text()),
    )
    op.create_table(
        # cache_mode/cache_config are the ADR 0015 shape: a reference resolved through
        # agent_core/secrets.py::SecretResolver, never a plaintext credential. There is
        # deliberately no access_token column — see spec-plan.md § Data Changes.
        "repo_connections",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("org_id", sa.Text(), sa.ForeignKey("orgs.id"), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("remote_url", sa.Text(), nullable=False),
        sa.Column("default_branch", sa.Text()),
        sa.Column("cache_mode", sa.Text(), nullable=False),
        sa.Column("cache_config", sa.Text()),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("last_verified_at", sa.Text()),
    )


def downgrade() -> None:
    op.drop_table("repo_connections")
    op.drop_table("api_tokens")
    op.drop_table("platform_roles")
    op.drop_table("org_members")
    op.drop_table("orgs")
    op.drop_table("users")
