"""Drop the company-mode and per-repo execution-mode switches (unit R19, ADR 0149)

There is no company mode any more (ADR 0149): every hosted job reads through a per-run
clone regardless of org, and Claude Code only submits. The two switches this removes
never had an honest default once a plugin was connected (audit §3.2) and are now dead:

- `org_runtime_config.deployment_model` (`A｜B｜A-prime`, added `0026_org_runtime_config`,
  its `ck_org_runtime_config_deployment_model` CHECK) — the runtime no longer branches on it.
- `repo_connections.execution_mode` (`local｜hosted`, added `0027_repo_execution_mode`) —
  the `report_over_http`/`awaiting_runtime` local-runtime path it gated is deleted outright
  (VD10, Review Note 6), not folded into the hosted path under a new name.

`org_runtime_config.cloud_provider` and its own CHECK are untouched — Track C's cloud
target selection is unrelated to this switch. `runs.deployment_model` (`history.py`,
`instrumentation.py`) is untouched too: it stays as history, and ADR 0107's `"native"`
literal is still written there (VD10) — nothing in this migration touches `runs`.

Batch mode on both dialects (matching `0027_repo_execution_mode`'s downgrade and
`0052_repo_connections_scan_root`'s downgrade): SQLite has no prior migration dropping a
CHECK constraint, so the `org_runtime_config` batch explicitly drops
`ck_org_runtime_config_deployment_model` before the column — batch mode's SQLite rebuild
would otherwise try to carry a CHECK naming a column that no longer exists.

Revision ID: 0057_drop_execution_switches
Revises: 0056_product_questions
Create Date: 2026-09-17

"""
from alembic import op
import sqlalchemy as sa

revision = "0057_drop_execution_switches"
down_revision = "0056_product_questions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("org_runtime_config") as batch_op:
        batch_op.drop_constraint(
            "ck_org_runtime_config_deployment_model", type_="check"
        )
        batch_op.drop_column("deployment_model")
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("execution_mode")


def downgrade() -> None:
    with op.batch_alter_table("org_runtime_config") as batch_op:
        batch_op.add_column(
            sa.Column(
                "deployment_model", sa.Text(), nullable=False, server_default="B"
            )
        )
        batch_op.create_check_constraint(
            "ck_org_runtime_config_deployment_model",
            "deployment_model IN ('A', 'B', 'A-prime')",
        )
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.add_column(
            sa.Column(
                "execution_mode", sa.Text(), nullable=False, server_default="local"
            )
        )
