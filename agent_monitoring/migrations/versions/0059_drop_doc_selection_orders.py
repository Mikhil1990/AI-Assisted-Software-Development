"""Drop doc_selection_orders — the cached document ranking is retired (ADR 0161 §6)

ADR 0158 §2 cached a model-ranked document order per connection so an over-budget
repository's selection stayed deterministic across runs. ADR 0161 replaces the ranking
with a fixed, deterministic tiering rule (`doc_corpus.selection_order`): the order is now
a pure function of path strings and ticked parts, so nothing needs caching to stay stable.
A cache with nothing left to cache is dead weight — dropping it is cheaper than a comment
explaining why it is unused.

Revision ID: 0059_drop_doc_selection_orders
Revises: 0058_doc_selection_orders
Create Date: 2026-09-18

"""
from alembic import op
import sqlalchemy as sa

revision = "0059_drop_doc_selection_orders"
down_revision = "0058_doc_selection_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("idx_doc_selection_orders_tenant", table_name="doc_selection_orders")
    op.drop_table("doc_selection_orders")


def downgrade() -> None:
    op.create_table(
        "doc_selection_orders",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("tree_hash", sa.Text(), nullable=False),
        sa.Column("ordered_paths_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("repo_connection_id", name="uq_doc_selection_order_connection"),
    )
    op.create_index("idx_doc_selection_orders_tenant", "doc_selection_orders", ["tenant_id"])
