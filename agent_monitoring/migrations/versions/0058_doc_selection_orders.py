"""doc_selection_orders — the cached ranking of a connection's documents (ADR 0158 §2)

One row per repo connection, holding the order its mirrored documents were last ranked in
and a fingerprint of the tree that ranking was made against.

Why it is stored rather than recomputed. Sections 01/03/12 are gated on an `input_digest`
(ADR 0048 §2): an unchanged product must produce a byte-identical input document, or every
onboard redrafts the product description, bumps `version` and re-stales every human
signature — the loop ADR 0135 and ADR 0143 each had to fix once already. When a
repository's documentation exceeds the per-repo character budget, *which* documents are
read has to be decided, and an LLM asked to decide it answers slightly differently every
time. Caching the answer against `tree_hash` makes the selection deterministic for an
unchanged tree while still letting a model do the deciding: same tree, same order, same
digest, no call.

`tree_hash` is `agent_core.doc_corpus.compute_tree_hash` — sha256 over each mirrored
file's path and `content_hash`. Any edit, addition or deletion moves it, which is exactly
when a re-rank is warranted.

Deliberately a cache, not a record: there is no version history, no `produced_by` and no
ratification machinery. A missing or stale row costs one ranking call, never correctness —
`doc_corpus.fallback_order` is a complete deterministic order on its own.

Additive only. Cascade-delete on the connection is done in `db.delete_repo_connection`,
the same way `doc_mirror_files` is (no FK is declared on either).

Revision ID: 0058_doc_selection_orders
Revises: 0057_drop_execution_switches
Create Date: 2026-09-18

"""
from alembic import op
import sqlalchemy as sa

revision = "0058_doc_selection_orders"
down_revision = "0057_drop_execution_switches"
branch_labels = None
depends_on = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_index("idx_doc_selection_orders_tenant", table_name="doc_selection_orders")
    op.drop_table("doc_selection_orders")
