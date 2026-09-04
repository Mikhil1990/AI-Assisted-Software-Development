"""org_cloud_grants — the AWS region list (unit R16, ADR 0087, spec phase-b/34
`tasks/01`)

Every AWS grant today reads exactly one region, resolved through a three-deep silent
fallback (`AGENT_AWS_REGION` -> a nonexistent `org_runtime_config["aws_region"]` key ->
the literal `"us-east-1"`) shared across `agent_monitoring/api.py` and three read call
sites. A customer whose resources sit outside `us-east-1`, or spread across several
regions, gets a grant that validates cleanly and then reads back empty or wrong.

One column, `aws_regions` (Text, nullable, comma-separated — matching `feature_scopes`'s
existing convention on this same table), holding the region **list** a customer
configures for their AWS grant. AWS-only in practice; NULL/unused for `azure`/`gcp` rows,
so no `CHECK` constraint is needed.

Same reasoning `0031` already used to put the whole table here rather than on
`org_runtime_config` (VD1, ADR 0087 §1): a region list is **per-grant, customer-declared**
state with a lifecycle, not a deployment-wide routing default, and `org_runtime_config`'s
full-replace upsert would let a partial write silently clobber other grant fields.

**An empty/unconfigured `aws_regions` blocks validate and every read on the federated
path — it is never a trigger to fall back to `AGENT_AWS_REGION` or `"us-east-1"`** (VD2,
ADR 0087 §2). This migration only adds the column; the blocking behavior lives in
`agent_core/cloud_credentials.py::validate_aws_grant` and the three read call sites
(`tasks/01`-`02`).

A pre-R16 AWS grant is not automatically usable: `aws_regions` is NULL on every grant
created before this unit ships, and there is deliberately no backfill from the old
`AGENT_AWS_REGION`/`us-east-1` default — that default may have been silently wrong all
along (ADR 0087 §*Consequences*).

Revision ID: 0038_aws_grant_regions
Revises: 0037_connector_remediation_cache
Create Date: 2026-09-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0038_aws_grant_regions"
down_revision = "0037_connector_remediation_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("org_cloud_grants", sa.Column("aws_regions", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("org_cloud_grants", "aws_regions")
