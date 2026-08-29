"""onboarding state + product-rules override on repo_connections (Phase D spec 06, D2/D3)

Two additive, nullable text columns on `repo_connections` — no new table, per the spec
plan's Data Changes section ("No new table if that state fits the connection row").
`onboarding_state` is one JSON blob (checklist step statuses/counts/errors), matching
`context_snapshots.context_json`'s existing structured-JSON-in-a-text-column convention
rather than a column per checklist step. `product_rules_override` holds a user-accepted
starter `product-rules.md` body (D3's "start from a template" action) — there is no
durable server-side clone to write the file into (D1/D2), so the ephemeral onboarding job
writes this text into the clone before generating the map on each run instead.

Revision ID: 0006_onboarding_state
Revises: 0005_actor_attribution
Create Date: 2026-08-23

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0006_onboarding_state"
down_revision = "0005_actor_attribution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repo_connections", sa.Column("onboarding_state", sa.Text(), nullable=True))
    op.add_column("repo_connections", sa.Column("product_rules_override", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("repo_connections") as batch_op:
        batch_op.drop_column("product_rules_override")
        batch_op.drop_column("onboarding_state")
