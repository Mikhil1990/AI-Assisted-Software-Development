"""product_profiles — every v1 profile moves to questionnaire v2 (unit U2, ADR 0134 §4)

A data migration, no DDL. v2 is v1 plus the required `repositories` question, with
`primary_language` / `build_command` / `test_command` relaxed to optional; every v1
`field_key` exists in v2, so no `product_profile_answers` row changes and every signed
`profile_ratification` keeps the per-answer versions it recorded. Gates are not re-opened
here: a category newly complete under v2 opens its gate on the next answer, as today
(phase-b/40 VD9).

Downgrade is a no-op: which rows were v1 before this migration is not recorded, so moving
them back would move profiles that were created on v2.

Revision ID: 0053_product_profiles_ontology_v2
Revises: 0052_repo_connections_scan_root
Create Date: 2026-09-15

"""
from alembic import op

revision = "0053_product_profiles_ontology_v2"
down_revision = "0052_repo_connections_scan_root"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE product_profiles SET ontology_version = 2 WHERE ontology_version = 1")


def downgrade() -> None:
    """No-op — which profiles were v1 is not recorded (see the module docstring)."""
