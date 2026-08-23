"""org_agent_settings: per-org agent enable/disable (Phase D spec 02, D2/D3)

Org-wide only — no `repo_scope_json` column (D2 resolved against the spec plan's Data
Changes section, which predates that answer; see the spec's Review Notes). A missing row
for an (org_id, agent_name) pair means default-enabled — enforced in
agent_monitoring/api.py, never in agent_core/ (D3, hosted-only enforcement).

Revision ID: 0004_org_agent_settings
Revises: 0003_tenant_scoping_backfill
Create Date: 2026-08-23

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0004_org_agent_settings"
down_revision = "0003_tenant_scoping_backfill"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_agent_settings",
        sa.Column("org_id", sa.Text(), sa.ForeignKey("orgs.id"), primary_key=True),
        sa.Column("agent_name", sa.Text(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("org_agent_settings")
