"""product_blocks, product_seams, seam_consumers, block_realizations — the roster
(unit D8, ADR 0093 §1/§2/§4, spec phase-d/17 `tasks/03`); retire
`section_correspondence_edges` (unit D2, migration `0024`) into `block_realizations`.

A seam is a **node**, not an edge: `product_seams` carries exactly one
`provider_block_key` (a contract has one owner or none), `seam_consumers` is the
separate consumer list (ADR 0093 §1). Blocks are rows at "one deployable thing" grain
(§2), unenforced by design. `block_realizations` generalizes `section_correspondence_edges`
from one repo to many — one block may span repos, one repo may own several blocks (§4).

**None of the four new tables carries `status`, `version`, `ratified_by`, or
`ratified_against_version`** — a roster row is never individually signed (ADR 0092 §3);
it belongs to exactly one arc42 section (`describing_section`) and inherits that
section's owner and staleness for free.

`section_correspondence_edges` is dropped outright — its own docstring (migration
`0024`) already calls it a disposable projection, and `block_realizations` is its
product-scoped, multi-repo replacement.

Additive for the four new tables; destructive only for `section_correspondence_edges`,
which was itself documented as safe to lose (phase-c/01 posture — "losing it is not a
data-loss event").

Revision ID: 0041_product_roster
Revises: 0040_baseline_sections_product_scope
Create Date: 2026-09-05

"""
from alembic import op
import sqlalchemy as sa

revision = "0041_product_roster"
down_revision = "0040_baseline_sections_product_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_blocks",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("block_key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("owner_persona", sa.Text(), nullable=True),
        sa.Column("describing_section", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("product_id", "block_key", name="uq_product_block_key"),
    )
    op.create_index("idx_product_blocks_product", "product_blocks", ["product_id"])

    op.create_table(
        "product_seams",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("seam_key", sa.Text(), nullable=False),
        sa.Column("provider_block_key", sa.Text(), nullable=False),
        sa.Column("contract_kind", sa.Text(), nullable=False),
        sa.Column("identifier", sa.Text(), nullable=False),
        sa.Column("owner_persona", sa.Text(), nullable=True),
        sa.Column("stability", sa.Text(), nullable=True),
        sa.Column("relationship", sa.Text(), nullable=True),
        sa.Column("describing_section", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("product_id", "seam_key", name="uq_product_seam_key"),
    )
    op.create_index("idx_product_seams_product", "product_seams", ["product_id"])

    op.create_table(
        "seam_consumers",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("seam_key", sa.Text(), nullable=False),
        sa.Column("consumer_block_key", sa.Text(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "product_id", "seam_key", "consumer_block_key", name="uq_seam_consumer"
        ),
    )
    op.create_index("idx_seam_consumers_product", "seam_consumers", ["product_id"])

    op.create_table(
        "block_realizations",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("block_key", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "product_id", "repo_connection_id", "block_key", "path",
            name="uq_block_realization",
        ),
    )
    op.create_index("idx_block_realizations_product", "block_realizations", ["product_id"])

    op.drop_index(
        "idx_section_correspondence_repo_connection",
        table_name="section_correspondence_edges",
    )
    op.drop_index("idx_section_correspondence_tenant", table_name="section_correspondence_edges")
    op.drop_table("section_correspondence_edges")


def downgrade() -> None:
    op.create_table(
        "section_correspondence_edges",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("arc42_section", sa.Text(), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "repo_connection_id", "arc42_section", "artifact_path", "source",
            name="uq_section_correspondence_edge",
        ),
    )
    op.create_index(
        "idx_section_correspondence_tenant", "section_correspondence_edges", ["tenant_id"]
    )
    op.create_index(
        "idx_section_correspondence_repo_connection",
        "section_correspondence_edges",
        ["repo_connection_id"],
    )

    op.drop_index("idx_block_realizations_product", table_name="block_realizations")
    op.drop_table("block_realizations")
    op.drop_index("idx_seam_consumers_product", table_name="seam_consumers")
    op.drop_table("seam_consumers")
    op.drop_index("idx_product_seams_product", table_name="product_seams")
    op.drop_table("product_seams")
    op.drop_index("idx_product_blocks_product", table_name="product_blocks")
    op.drop_table("product_blocks")
