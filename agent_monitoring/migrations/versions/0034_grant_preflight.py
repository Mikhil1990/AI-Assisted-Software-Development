"""org_cloud_grants — the pre-flight readiness declaration (unit R14, ADR 0082 §2, spec
phase-b/32 `tasks/01`)

Before step 1 mints anything, the admin is asked — in plain terms — whether they can
create the identity this cloud's connect artifact needs (an IAM role on AWS, a service
account plus a Workload Identity provider on GCP, an enterprise application plus role
assignments on Azure). *I don't know* is a first-class answer.

**We cannot verify any of this** — at connect time there is no access to the customer's
cloud, by design — so the declaration is self-reported and the copy says so (VD3). It is
not a gate: a wrong "yes" lands in the ordinary failure path with `principal_not_found`,
which is a better outcome than not asking. What it *is* is the input that decides whether
this org's flow is self-serve or delegated — `tasks/02` routes on it, and R15's
remediation pass needs to know which it is before telling anyone to go and fix something
they cannot reach (ADR 0082 §2).

One nullable text column, `preflight_can_create_identity`, holding `'yes'` / `'no'` /
`'unknown'`. NULL is the honest value for a grant created before R14 or through the
scripted API path that never asks — three states are distinguishable in storage, and NULL
is a fourth meaning "not declared". It is settable at create time and mutable by PATCH
afterwards, because an admin who answered *I don't know* and then learns they *can* should
not have to delete the grant — which would re-mint the audience (VD2) — to switch to the
self-serve flow.

Revision id kept short (the Postgres `alembic_version.version_num` is `VARCHAR(32)` and a
fresh Postgres `alembic upgrade head` already fails at `0016` — see `0033`'s note; this
does not deepen that).

Revision ID: 0034_grant_preflight
Revises: 0033_cloud_grant_evidence
Create Date: 2026-09-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0034_grant_preflight"
down_revision = "0033_cloud_grant_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "org_cloud_grants",
        sa.Column("preflight_can_create_identity", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("org_cloud_grants", "preflight_can_create_identity")
