"""repo_connections: product_rules_override -> repo_profile (+ repo_profile_version)
(unit D9, ADR 0096 §1, spec phase-d/18 `tasks/01`)

The connection document is **renamed and retargeted**, not rebuilt (ADR 0096 §1 / VD2):
`repo_connections.product_rules_override` already physically holds a document body on the
connection and `RepoOnboarder.materialize` already writes it into the checkout. This
migration only renames the column (semantics unchanged — text, nullable) and adds
`repo_profile_version`, the content hash of the current body, populated from `tasks/04`
onward and left NULL here.

**No new table.** No `repo_docs`, no ratification columns, no staleness columns (VD8).

`downgrade()` restores the old column name and drops `repo_profile_version`.

Revision ID: 0043_repo_profile
Revises: 0042_dossier_product_scope
Create Date: 2026-09-06

"""
from alembic import op
import sqlalchemy as sa

revision = "0043_repo_profile"
down_revision = "0042_dossier_product_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.alter_column(
            "product_rules_override", new_column_name="repo_profile", existing_type=sa.Text()
        )
        batch_op.add_column(sa.Column("repo_profile_version", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("repo_profile_version")
        batch_op.alter_column(
            "repo_profile", new_column_name="product_rules_override", existing_type=sa.Text()
        )
