"""connector_remediation_cache — the org-wide shared remediation cache (unit R15, spec
phase-b/33 `tasks/02`, ADR 0083 §4, VD8)

Keyed by failure class + a redacted signature of the failure — **never** per-org, and
deliberately carrying no `tenant_id`. That is the point of this table: the second org to
hit the same failure gets the answer with no egress at all. Every column here is either our
own curated output or already-redacted text — nothing that reaches this table has skipped
the redaction boundary (`agent_core/connector_remediation.py::redact_text` /
`_redact_document`). `redacted_query` is the same already-redacted text `signature` was
computed from, kept only so a wrong entry can be found and deleted (spec Evaluation
Criterion 9); `explanation` / `command` are the pass's own output, produced from redacted
input in the first place, so a row here can never carry an identifier from the org whose
failure populated it (Criterion 6).

The pass in `agent_core/` holds no database handle (ADR 0083 §2, VD2/VD4) — it sees this
table only through the `RemediationCache` protocol, and `agent_monitoring/api.py` supplies
the concrete adapter, exactly as it already does for `model_pass_telemetry` (migration
`0036`).

Additive only: no change to any existing table.

Revision ID: 0037_connector_remediation_cache
Revises: 0036_model_pass_telemetry
Create Date: 2026-09-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0037_connector_remediation_cache"
down_revision = "0036_model_pass_telemetry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "connector_remediation_cache",
        sa.Column("failure_class", sa.Text(), nullable=False),
        sa.Column("signature", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("command", sa.Text(), nullable=True),
        sa.Column("retry", sa.Boolean(), nullable=False),
        sa.Column("redacted_query", sa.Text(), nullable=True),
        sa.Column("learned_from", sa.Text(), nullable=True),
        sa.Column("learned_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("failure_class", "signature"),
    )


def downgrade() -> None:
    op.drop_table("connector_remediation_cache")
