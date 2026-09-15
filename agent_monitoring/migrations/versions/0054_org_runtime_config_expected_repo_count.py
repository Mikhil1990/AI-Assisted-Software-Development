"""org_runtime_config.expected_repo_count — the admin states how many repos make the
product (unit U3, ADR 0139 VD1, spec phase-b/41 tasks/01)

A nullable `INTEGER`, `CHECK (expected_repo_count IS NULL OR expected_repo_count >= 1)`.
Null means an admin has not answered the question yet — Settings then shows the question
before the connect form (ADR 0139 §Consequences). There is no maximum (ADR 0139 §Rejected
"a per-org maximum repo count as a cost control").

Written only through its own dedicated store function
(`set_org_expected_repo_count`) rather than through `upsert_org_runtime_config`'s
full-replace shape — that upsert is submitted whole by the (separate) cloud runtime-config
form, which knows nothing about this column, and would silently null it out on every save
otherwise.

Revision ID: 0054_org_runtime_config_expected_repo_count
Revises: 0053_product_profiles_ontology_v2
Create Date: 2026-09-16

"""
from alembic import op
import sqlalchemy as sa

revision = "0054_org_runtime_config_expected_repo_count"
down_revision = "0053_product_profiles_ontology_v2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("org_runtime_config") as batch_op:
        batch_op.add_column(sa.Column("expected_repo_count", sa.Integer(), nullable=True))
        batch_op.create_check_constraint(
            "ck_org_runtime_config_expected_repo_count",
            "expected_repo_count IS NULL OR expected_repo_count >= 1",
        )


def downgrade() -> None:
    with op.batch_alter_table("org_runtime_config") as batch_op:
        batch_op.drop_constraint("ck_org_runtime_config_expected_repo_count", type_="check")
        batch_op.drop_column("expected_repo_count")
