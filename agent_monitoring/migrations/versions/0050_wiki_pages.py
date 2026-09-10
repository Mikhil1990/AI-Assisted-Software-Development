"""wiki_pages: one product how-to wiki per tenant — five authored pages, one compiled
slot per observed work kind, and one compiled view per agent skill (unit D18,
ADR 0112 §6/§7/§8, spec phase-d/27 `tasks/02`)

One `create_table` in the `0044_packets_table` / `0049_experience_entries` house style.
This is the WikiSkill store: the curated how-to layer that sits between the raw
`experience_entries` outcome record and what an agent actually loads.

- **One wiki per product** (VD3) — scoped by `tenant_id` and nothing else
  (`org_id ≡ tenant_id`, VD12). There is no agent-partitioned wiki; a compiled skill is
  a `scope='agent:<key>'` row holding a **view** of the one product wiki, never a fork
  of it. Per-agent duplication is exactly the redundancy the 2026-09-08 AGENTS.md
  research entry measured as harmful (no task-success gain at >20% inference cost).
- **Six page kinds** (VD9): five authored product pages
  (`who_signs｜always_ask_never｜feature_lifecycle｜recurring_skills｜brain_pointer`) and
  one compiled kind (`learned:<work_kind>`), one page per work kind **actually
  observed** — a kind never seen has no page, so **no `learned:` page is seeded**.
- **Nothing here is signed and nothing is stale** (VD10, ADR 0035). A compiled skill is
  an `observed` object: no `signed_by` / `signed_at` / `signed_against` column, no
  `stale` column, and no route may create an approval or be reachable from an approvals
  queue.

`downgrade()` drops the table.

Revision ID: 0050_wiki_pages
Revises: 0049_experience_entries
Create Date: 2026-09-10

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0050_wiki_pages"
down_revision = "0049_experience_entries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "wiki_pages",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),  # org_id ≡ tenant_id (VD12) — the only scope column
        sa.Column("scope", sa.Text(), nullable=False),  # 'product' for pages 1–6; 'agent:<agent_key>' for a compiled skill view
        sa.Column("page_key", sa.Text(), nullable=False),  # authored key | 'learned:<work_kind>' | 'skill'
        sa.Column("origin", sa.Text(), nullable=False),  # 'authored' | 'compiled' — pages 1–5 are always 'authored' (VD9, enforced in agent_monitoring/wiki.py)
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),  # bumped on every write
        sa.Column("input_digest", sa.Text(), nullable=True),  # the compile's no-op gate, sessions.input_digest shape (ADR 0049 §3)
        sa.Column("updated_at", sa.Text(), nullable=False),  # ISO-8601 UTC
        sa.Column("updated_by", sa.Text(), nullable=True),  # a user id for 'authored'; the pass identifier for 'compiled'
    )
    op.create_index(
        "idx_wiki_pages_key",
        "wiki_pages",
        ["tenant_id", "scope", "page_key"],
        unique=True,
    )
    op.create_index(
        "idx_wiki_pages_origin",
        "wiki_pages",
        ["tenant_id", "origin"],
    )


def downgrade() -> None:
    op.drop_index("idx_wiki_pages_origin", table_name="wiki_pages")
    op.drop_index("idx_wiki_pages_key", table_name="wiki_pages")
    op.drop_table("wiki_pages")
