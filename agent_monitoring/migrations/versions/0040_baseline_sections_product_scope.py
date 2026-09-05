"""baseline_sections: product scope lift (unit D8, ADR 0092 §1/§2/§6, spec phase-d/17
`tasks/01`)

`baseline_sections` moves from `UNIQUE(repo_connection_id, arc42_section)` to
`UNIQUE(product_id, arc42_section)` — `product_id` is `product_profiles.id`
(ADR 0077's one-profile-per-org, resolved the same way
`db.get_or_create_org_product_profile` does: the org's earliest profile row, created
on first need). The section becomes a property of the product; the repository is no
longer part of its identity (ADR 0092 §1).

Backfill, in three passes:

1. **Resolve.** For each distinct `repo_connection_id` already in the table, resolve
   its `org_id` from `repo_connections`, then that org's product profile — creating
   one (name = the org's name, else `"Product"`; `ontology_version=1`, the only
   authored version at the time this migration was written) if none exists yet. Every
   row of that connection is stamped with the resolved `product_id`.
2. **Collide.** Group the now-stamped rows by `(product_id, arc42_section)`. A group of
   size 1 needs nothing. A group with **two or more `ratified` rows fails the
   migration outright** — ADR 0039: nothing may quietly clear a human signature — naming
   the org, the section and every colliding row id, and deleting nothing. A group with
   **at most one** `ratified` row keeps that row (else the highest `version`, ties
   broken by the latest `updated_at`); the losing rows are deleted and each one's id,
   section and version is printed.
3. **Constrain.** `product_id` becomes `NOT NULL`, the old
   `UniqueConstraint(repo_connection_id, arc42_section)` and its index are dropped,
   `repo_connection_id` itself is dropped, and `UniqueConstraint(product_id,
   arc42_section)` plus `idx_baseline_sections_product` replace them.

`downgrade()` restores the column and constraint shape but **cannot** restore which
connection each row came from — that mapping is exactly what the collision pass may
have collapsed many-to-one, and repo-connection identity was deleted, not archived.
Every row downgrades with a NULL `repo_connection_id`; a caller relying on the old
scoping after a downgrade must re-onboard.

Revision ID: 0040_baseline_sections_product_scope
Revises: 0039_founder_links
Create Date: 2026-09-05

"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0040_baseline_sections_product_scope"
down_revision = "0039_founder_links"
branch_labels = None
depends_on = None

_FALLBACK_ONTOLOGY_VERSION = 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def upgrade() -> None:
    bind = op.get_bind()

    op.add_column("baseline_sections", sa.Column("product_id", sa.Text(), nullable=True))

    # --- pass 1: resolve each connection's product_id --------------------------------
    connection_ids = [
        row[0]
        for row in bind.execute(
            sa.text("SELECT DISTINCT repo_connection_id FROM baseline_sections")
        ).fetchall()
    ]

    org_of_connection: dict = {}
    for connection_id in connection_ids:
        row = bind.execute(
            sa.text("SELECT org_id FROM repo_connections WHERE id = :id"),
            {"id": connection_id},
        ).fetchone()
        if row is not None:
            org_of_connection[connection_id] = row[0]

    product_of_org: dict = {}
    for org_id in sorted(set(org_of_connection.values())):
        row = bind.execute(
            sa.text(
                "SELECT id FROM product_profiles WHERE tenant_id = :org_id "
                "ORDER BY created_at, id LIMIT 1"
            ),
            {"org_id": org_id},
        ).fetchone()
        if row is not None:
            product_of_org[org_id] = row[0]
            continue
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

    for connection_id, org_id in org_of_connection.items():
        bind.execute(
            sa.text(
                "UPDATE baseline_sections SET product_id = :pid WHERE repo_connection_id = :cid"
            ),
            {"pid": product_of_org[org_id], "cid": connection_id},
        )

    # --- pass 2: collide -----------------------------------------------------------
    groups = bind.execute(
        sa.text(
            "SELECT product_id, arc42_section FROM baseline_sections "
            "WHERE product_id IS NOT NULL GROUP BY product_id, arc42_section HAVING COUNT(*) > 1"
        )
    ).fetchall()

    org_of_product = {p: o for o, p in product_of_org.items()}

    for product_id, arc42_section in groups:
        rows = bind.execute(
            sa.text(
                "SELECT id, status, version, updated_at FROM baseline_sections "
                "WHERE product_id = :pid AND arc42_section = :sec"
            ),
            {"pid": product_id, "sec": arc42_section},
        ).fetchall()
        ratified = [r for r in rows if r[1] == "ratified"]
        if len(ratified) >= 2:
            org_id = org_of_product.get(product_id, product_id)
            ids = ", ".join(r[0] for r in ratified)
            raise RuntimeError(
                f"migration 0040: org {org_id!r} section {arc42_section!r} has "
                f"{len(ratified)} ratified baseline_sections rows colliding at "
                f"product scope ({product_id!r}): {ids}. A human must resolve this "
                "collision before upgrading — nothing was deleted."
            )
        if ratified:
            keep_id = ratified[0][0]
        else:
            keep_id = sorted(rows, key=lambda r: (r[2], r[3]))[-1][0]
        for row_id, _status, version, _updated_at in rows:
            if row_id == keep_id:
                continue
            print(
                f"migration 0040: dropping baseline_sections row {row_id} "
                f"(product {product_id}, section {arc42_section}, version {version}) "
                f"— superseded by {keep_id}"
            )
            bind.execute(sa.text("DELETE FROM baseline_sections WHERE id = :id"), {"id": row_id})

    # --- pass 3: constrain -----------------------------------------------------------
    op.drop_index("idx_baseline_sections_repo_connection", table_name="baseline_sections")

    with op.batch_alter_table("baseline_sections") as batch_op:
        batch_op.alter_column("product_id", existing_type=sa.Text(), nullable=False)
        batch_op.drop_constraint("uq_baseline_section_connection", type_="unique")
        batch_op.drop_column("repo_connection_id")
        batch_op.create_unique_constraint(
            "uq_baseline_section_product", ["product_id", "arc42_section"]
        )

    op.create_index("idx_baseline_sections_product", "baseline_sections", ["product_id"])


def downgrade() -> None:
    op.add_column("baseline_sections", sa.Column("repo_connection_id", sa.Text(), nullable=True))

    with op.batch_alter_table("baseline_sections") as batch_op:
        batch_op.drop_constraint("uq_baseline_section_product", type_="unique")
        batch_op.drop_column("product_id")
        batch_op.create_unique_constraint(
            "uq_baseline_section_connection", ["repo_connection_id", "arc42_section"]
        )

    op.drop_index("idx_baseline_sections_product", table_name="baseline_sections")
    op.create_index(
        "idx_baseline_sections_repo_connection", "baseline_sections", ["repo_connection_id"]
    )
