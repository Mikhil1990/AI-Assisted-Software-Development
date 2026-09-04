"""org_cloud_grants — durable validation evidence and the `check_failed` status (unit
R13, ADR 0081, spec phase-b/31 `tasks/01`)

`0031` gave a grant three lifecycle fields — `status`, `last_error`, `last_validated_at` —
and nothing else survives a validate past the one HTTP response. `checks[]`, `warnings[]`
and `write_capable_roles[]` (the full VD5 outcome `agent_core/cloud_credentials.py`'s
`validate_*_grant` functions already compute) existed only in memory, so an over-privilege
warning — the one case ADR 0078 VD5(d) deliberately lets activate anyway — vanished on the
next page load. This migration gives that outcome a home.

Four evidence columns, JSON-serialized text like every other structured blob this repo
stores (`org_runtime_config`, `checks_json` elsewhere): `validation_checks`,
`validation_warnings`, `write_capable_roles`. A fourth, `validation_failure_class`, stays
NULL until `tasks/02` populates it — this migration only reserves the column, no
classifier ships here (K7 / spec Out of scope).

`validation_raw_error` carries the provider's unedited text, or (on `check_failed`) our
own platform-side exception text — never a paraphrase, per ADR 0081 §3. `validated_by`
records the actor, matching every other `updated_by` column in this table.

**Two timestamps, not one** (ADR 0081 §2 VD3 — a `check_failed` must never clear prior
evidence). `last_validated_at` keeps its existing meaning: the last time real evidence —
an `active`, `invalid` or `pending` outcome the customer's cloud actually answered — was
recorded. The new `last_check_attempted_at` updates on *every* validate call, including a
`check_failed` one, so a `check_failed` grant can show both "we could not check this just
now" and "last time we could tell, here is what we found" without a history table (VD1,
`Explicitly deferred`).

`status`'s `CheckConstraint` (`0031`) is rewritten to admit `check_failed` — a schema
change, not a string change, because SQLite enforces `CHECK` and a bare string value would
silently violate it. SQLite has no `ALTER TABLE ... DROP CONSTRAINT`; batch mode rebuilds
the table, matching `0011`/`0022`'s precedent for constrained columns on this backend.

Postgres note (tasks/01 ⚠️ Before you start): a fresh `alembic upgrade head` on Postgres
already fails before this revision, at `0016_run_cost_and_prompt_telemetry`, because
`alembic_version.version_num` is `VARCHAR(32)` and several revision ids run 33-34
characters. That defect predates this unit and is out of scope here — this file's own
revision id is kept to 25 characters so it does not deepen the problem, but the Postgres
path is unverified for this migration, same as every migration after `0016` today.

Revision ID: 0033_cloud_grant_evidence
Revises: 0032_azure_grant_scope_bindings
Create Date: 2026-09-03

"""
from alembic import op
import sqlalchemy as sa

revision = "0033_cloud_grant_evidence"
down_revision = "0032_azure_grant_scope_bindings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "org_cloud_grants",
        sa.Column("validation_checks", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "org_cloud_grants",
        sa.Column("validation_warnings", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "org_cloud_grants",
        sa.Column("write_capable_roles", sa.Text(), nullable=False, server_default="[]"),
    )
    # Reserved for tasks/02's classifier. NULL is the honest value for evidence recorded
    # before the taxonomy existed, and for every check_failed row (platform errors are not
    # classified into the connector taxonomy — Review Note 4).
    op.add_column(
        "org_cloud_grants", sa.Column("validation_failure_class", sa.Text(), nullable=True)
    )
    op.add_column(
        "org_cloud_grants", sa.Column("validation_raw_error", sa.Text(), nullable=True)
    )
    op.add_column("org_cloud_grants", sa.Column("validated_by", sa.Text(), nullable=True))
    op.add_column(
        "org_cloud_grants", sa.Column("last_check_attempted_at", sa.Text(), nullable=True)
    )

    with op.batch_alter_table("org_cloud_grants") as batch_op:
        batch_op.drop_constraint("ck_org_cloud_grants_status", type_="check")
        batch_op.create_check_constraint(
            "ck_org_cloud_grants_status",
            "status IN ('pending', 'active', 'invalid', 'check_failed', 'revoked')",
        )


def downgrade() -> None:
    with op.batch_alter_table("org_cloud_grants") as batch_op:
        batch_op.drop_constraint("ck_org_cloud_grants_status", type_="check")
        batch_op.create_check_constraint(
            "ck_org_cloud_grants_status",
            "status IN ('pending', 'active', 'invalid', 'revoked')",
        )
    op.drop_column("org_cloud_grants", "last_check_attempted_at")
    op.drop_column("org_cloud_grants", "validated_by")
    op.drop_column("org_cloud_grants", "validation_raw_error")
    op.drop_column("org_cloud_grants", "validation_failure_class")
    op.drop_column("org_cloud_grants", "write_capable_roles")
    op.drop_column("org_cloud_grants", "validation_warnings")
    op.drop_column("org_cloud_grants", "validation_checks")
