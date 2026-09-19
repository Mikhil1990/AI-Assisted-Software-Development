"""The product wiki HTTP routes (unit D18, ADR 0112 §6/§7/§8, spec phase-d/27 `tasks/02`).

Split into its own module so the VD10 property is checkable at a glance: **nothing here
touches the sign-off machinery.** A compiled skill is an `observed` object — never
signed, never a gate, never on a persona's decision queue.

Routes:
- `GET /api/wiki/pages` — every page for the caller's tenant (optional `scope` / `origin`
  filters). First-use seeding runs here.
- `GET /api/wiki/pages/{scope}/{page_key}` — one page.
- `PUT /api/wiki/pages/{scope}/{page_key}` — edit one of the **five authored** product
  pages only (admin-gated, ADR 0045). A `learned:<kind>` or `agent:<key>` page is a
  compiled artefact and is refused `403` — the compile itself is `tasks/03`, not here.

Tenant scope is `identity.org_id` (`org_id ≡ tenant_id`, VD12).
"""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from agent_monitoring import db, wiki
from agent_monitoring.api._helpers import (
    Identity,
    _require_org_admin,
    require_org_csrf_header,
    require_org_identity,
)


_INTERNAL_SCOPES = ("audit", "log-profile")


class WikiPageUpdateRequest(BaseModel):
    body_md: str
    version: Optional[int] = None


def register_wiki_routes(app) -> None:
    @app.get("/api/wiki/pages")
    def api_list_wiki_pages(
        scope: Optional[str] = None,
        origin: Optional[str] = None,
        identity: Identity = Depends(require_org_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            wiki.ensure_wiki_seeded(conn, identity.org_id)
            # `scope=agent:*` (or any `<prefix>:*`) is a prefix match — the runtime's
            # compiled-skill fetch (unit D18, ADR 0112 §8) reads every `agent:<key>` row
            # in one call. A plain `scope` value stays an exact match.
            if scope and scope.endswith(":*"):
                prefix = scope[:-1]
                pages = [
                    p
                    for p in db.list_wiki_pages(conn, identity.org_id, origin=origin)
                    if str(p["scope"]).startswith(prefix)
                ]
            else:
                pages = db.list_wiki_pages(conn, identity.org_id, scope=scope, origin=origin)
            # `scope="audit"` (phase-b/46 VD10) and `scope="log-profile"` (phase-b/48, ADR 0174
            # §5) are internal stores, never wiki pages.
            return [p for p in pages if p["scope"] not in _INTERNAL_SCOPES]
        finally:
            conn.close()

    @app.get("/api/wiki/pages/{scope}/{page_key}")
    def api_get_wiki_page(
        scope: str, page_key: str, identity: Identity = Depends(require_org_identity)
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            wiki.ensure_wiki_seeded(conn, identity.org_id)
            page = db.get_wiki_page(conn, identity.org_id, scope, page_key)
        finally:
            conn.close()
        if page is None or scope in _INTERNAL_SCOPES:
            raise HTTPException(status_code=404, detail="wiki page not found")
        return page

    @app.put("/api/wiki/pages/{scope}/{page_key}")
    def api_put_wiki_page(
        scope: str,
        page_key: str,
        body: WikiPageUpdateRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        """Edit one of the five authored product pages. A compiled page (`learned:<kind>`
        or an `agent:<key>` skill) is refused `403` — pages 1–5 are the only editable
        target (VD9). Writes no sign-off row and calls no `notify_*`, ever (VD10)."""
        if scope != wiki.PRODUCT_SCOPE or page_key not in wiki.AUTHORED_PAGE_KEYS:
            raise HTTPException(
                status_code=403,
                detail="only the five authored product pages are editable (VD9)",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            wiki.ensure_wiki_seeded(conn, identity.org_id)
            current = db.get_wiki_page(conn, identity.org_id, scope, page_key)
            if (
                body.version is not None
                and current is not None
                and body.version != current["version"]
            ):
                raise HTTPException(
                    status_code=409,
                    detail={"error": "wiki page version is stale", "page": current},
                )
            return db.upsert_wiki_page(
                conn,
                identity.org_id,
                scope=scope,
                page_key=page_key,
                body_md=body.body_md,
                origin="authored",
                updated_by=identity.user_id,
            )
        finally:
            conn.close()
