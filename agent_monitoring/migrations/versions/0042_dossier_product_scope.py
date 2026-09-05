"""dossiers: product scope + dossier_touches + dossier_handoffs (unit D8, ADR 0094
§2/§3, spec phase-d/17 `tasks/06`)

**The last migration of unit D8** — the unit's budget is three (`0040`/`0041`/`0042`);
`dossier_handoffs` is created here rather than in `tasks/07` so `tasks/07` only writes
the row, and session B4 can depend on the table already existing.

1. **`dossiers.product_id`.** A dossier is a change proposal against **the product's**
   baseline, not one repo's (ADR 0094 §2). Add `product_id`, backfill it from each
   dossier's `repo_connection_id → repo_connections.org_id → product_profiles.id`
   (the same resolution `0040` used — the org's earliest profile row, created if the
   org has none), make it `NOT NULL`, index it, and **drop `repo_connection_id`**.
   `dossiers` has no unique constraint, so — unlike `0040` — **there is no collision
   pass**: two dossiers landing on the same `product_id` is the intended end state,
   nothing is dropped.

2. **`dossier_touches`.** One row per (block｜seam｜section) a dossier touches, stamped
   `predicted` (written at level 1, `tasks/07`) or `actual` (written at close,
   `tasks/09`). `UNIQUE(dossier_id, target_type, target_key, kind)` — the two `kind`s
   are **separate rows and neither overwrites the other**; B5's benchmark is exactly the
   comparison between them (ADR 0094 §5).

3. **`dossier_handoffs`.** The per-repo hand-off document, cut once at level-1 approval
   and **never regenerated on read** (ADR 0094 §3). `section_05_version` records which
   `baseline_sections` version of `"05"` it was derived from, so a later disagreement is
   attributable to a specific picture of the product. `UNIQUE(dossier_id,
   repo_connection_id)` — one hand-off per repo per dossier.

`downgrade()` restores `dossiers.repo_connection_id` (NULL — the mapping was collapsed,
not archived; a caller relying on it must re-open the dossier) and drops the two new
tables.

Revision ID: 0042_dossier_product_scope
Revises: 0041_product_roster
Create Date: 2026-09-05

"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0042_dossier_product_scope"
down_revision = "0041_product_roster"
branch_labels = None
depends_on = None

_FALLBACK_ONTOLOGY_VERSION = 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_product_for_org(bind, org_id: str, product_of_org: dict) -> str:
    """The org's product profile id — the earliest row, created (name = the org's name,
    else "Product"; `ontology_version=1`) if the org has none. Memoized in
    `product_of_org`. Identical to `0040`'s pass-1 resolution."""
    if org_id in product_of_org:
        return product_of_org[org_id]
    row = bind.execute(
        sa.text(
            "SELECT id FROM product_profiles WHERE tenant_id = :org_id "
            "ORDER BY created_at, id LIMIT 1"
        ),
        {"org_id": org_id},
    ).fetchone()
    if row is not None:
        product_of_org[org_id] = row[0]
        return row[0]
    org_row = bind.execute(
        sa.text("SELECT name FROM orgs WHERE id = :id"), {"id": org_id}
    ).fetchone()
    name = (org_row[0] if org_row else None) or "Product"
    new_id = str(uuid.uuid4())
    now = _now()
    bind.execute(
        sa.text(
            "INSERT INTO product_profiles "
            "(id, tenant_id, org_id, name, ontology_version, created_at, updated_at) "
            "VALUES (:id, :org_id, :org_id, :name, :ontology_version, :now, :now)"
        ),
        {
            "id": new_id,
            "org_id": org_id,
            "name": name,
            "ontology_version": _FALLBACK_ONTOLOGY_VERSION,
            "now": now,
        },
    )
    product_of_org[org_id] = new_id
    return new_id


def upgrade() -> None:
    bind = op.get_bind()

    op.add_column("dossiers", sa.Column("product_id", sa.Text(), nullable=True))

    dossiers = bind.execute(
        sa.text("SELECT id, tenant_id, repo_connection_id FROM dossiers")
    ).fetchall()
    product_of_org: dict = {}
    for dossier_id, tenant_id, repo_connection_id in dossiers:
        org_id = tenant_id
        row = bind.execute(
            sa.text("SELECT org_id FROM repo_connections WHERE id = :id"),
            {"id": repo_connection_id},
        ).fetchone()
        if row is not None:
            org_id = row[0]
        product_id = _resolve_product_for_org(bind, org_id, product_of_org)
        bind.execute(
            sa.text("UPDATE dossiers SET product_id = :pid WHERE id = :did"),
            {"pid": product_id, "did": dossier_id},
        )

    op.drop_index("idx_dossiers_repo_connection", table_name="dossiers")
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.alter_column("product_id", existing_type=sa.Text(), nullable=False)
        batch_op.drop_column("repo_connection_id")
    op.create_index("idx_dossiers_product", "dossiers", ["product_id"])

    op.create_table(
        "dossier_touches",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),  # block | seam | section
        sa.Column("target_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),  # predicted | actual
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "dossier_id", "target_type", "target_key", "kind", name="uq_dossier_touch"
        ),
    )
    op.create_index("idx_dossier_touches_dossier", "dossier_touches", ["dossier_id"])

    op.create_table(
        "dossier_handoffs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("document_json", sa.Text(), nullable=False),
        sa.Column("section_05_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "dossier_id", "repo_connection_id", name="uq_dossier_handoff"
        ),
    )
    op.create_index("idx_dossier_handoffs_dossier", "dossier_handoffs", ["dossier_id"])


def downgrade() -> None:
    op.drop_index("idx_dossier_handoffs_dossier", table_name="dossier_handoffs")
    op.drop_table("dossier_handoffs")
    op.drop_index("idx_dossier_touches_dossier", table_name="dossier_touches")
    op.drop_table("dossier_touches")

    op.add_column("dossiers", sa.Column("repo_connection_id", sa.Text(), nullable=True))
    op.drop_index("idx_dossiers_product", table_name="dossiers")
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.drop_column("product_id")
    op.create_index("idx_dossiers_repo_connection", "dossiers", ["repo_connection_id"])
