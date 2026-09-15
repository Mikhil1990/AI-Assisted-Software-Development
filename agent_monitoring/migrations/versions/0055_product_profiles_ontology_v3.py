"""product_profiles: v3 must-know facts (unit U3, ADR 0140 §1/§5, spec phase-b/41 tasks/02)

Data-only, both backends (VD5): every `product_profiles.ontology_version` moves to 3;
for each stored `repositories` answer, write a `parts` answer with one whole-repo item
per entry (`path=""`, `role`/`build_command`/`test_command` copied from `url`/`role`/
`build_command`/`test_command`). `CURRENT_ONTOLOGY_VERSION = 3`
(`agent_core/ontology/loader.py`, same commit).

Every v3 key already existed in v2 or v1 except `parts` (new) — `persona_owners` and
every other dropped v2 field are **left in `product_profile_answers` untouched**; ADR
0137 §4 (kept, ADR 0140 §1) is what stops them reaching drafting (`_load_product_
inputs` filters by the profile's own `ontology_version`), not deletion here. No signed
`profile_ratification` row is touched — none is re-opened (Review Note 7).

Idempotent: a profile that already has a `parts` answer is skipped, so a second run
writes no duplicate row. `parts` is a field no ontology before v3 defines, so every
`parts` row in the table was written by this migration — downgrade can safely delete
every one of them and is exact, not an approximation.

Downgrade: delete every `parts` answer row, then move every profile back to
`ontology_version = 2`. Symmetric with `0053`'s precedent except this one *is*
reversible, because (unlike v1→v2) v3 introduces a field no earlier version has ever
written.

Revision ID: 0055_product_profiles_ontology_v3
Revises: 0054_org_runtime_config_expected_repo_count
Create Date: 2026-09-16

"""
import hashlib
import json
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0055_product_profiles_ontology_v3"
down_revision = "0054_org_runtime_config_expected_repo_count"
branch_labels = None
depends_on = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _content_hash(value) -> str:
    """Mirrors `agent_monitoring.db_sqlite._profile_answer_hash` exactly — the migration
    writes rows through the same content-hash shape the store's upsert path relies on."""
    normalized = json.dumps(value, sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def upgrade() -> None:
    bind = op.get_bind()

    bind.execute(sa.text("UPDATE product_profiles SET ontology_version = 3 WHERE ontology_version < 3"))

    rows = bind.execute(
        sa.text(
            "SELECT product_profile_id, tenant_id, value_json "
            "FROM product_profile_answers WHERE field_key = 'repositories'"
        )
    ).fetchall()

    for product_profile_id, tenant_id, value_json in rows:
        already = bind.execute(
            sa.text(
                "SELECT id FROM product_profile_answers "
                "WHERE product_profile_id = :pid AND field_key = 'parts'"
            ),
            {"pid": product_profile_id},
        ).fetchone()
        if already is not None:
            continue

        try:
            repositories = json.loads(value_json) if value_json else None
        except (TypeError, ValueError):
            continue
        if not isinstance(repositories, list) or not repositories:
            continue

        parts = [
            {
                "repo_url": item.get("url"),
                "path": "",
                "role": item.get("role"),
                "build_command": item.get("build_command"),
                "test_command": item.get("test_command"),
            }
            for item in repositories
            if isinstance(item, dict)
        ]
        if not parts:
            continue

        now = _now()
        bind.execute(
            sa.text(
                "INSERT INTO product_profile_answers "
                "(id, tenant_id, product_profile_id, field_key, value_json, version, "
                " content_hash, status, ratified_against_version, ratified_by, ratified_at, "
                " produced_by, created_at, updated_at) "
                "VALUES (:id, :tenant_id, :pid, 'parts', :value_json, 1, :content_hash, "
                " 'observed', NULL, NULL, NULL, NULL, :now, :now)"
            ),
            {
                "id": str(uuid.uuid4()),
                "tenant_id": tenant_id,
                "pid": product_profile_id,
                "value_json": json.dumps(parts),
                "content_hash": _content_hash(parts),
                "now": now,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM product_profile_answers WHERE field_key = 'parts'"))
    bind.execute(sa.text("UPDATE product_profiles SET ontology_version = 2 WHERE ontology_version = 3"))
