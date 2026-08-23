# Task 01: Org-Switch Route & Retirement of the Server-Rendered UI

**Spec:** [Workspace Shell & Navigation Model](../spec-plan.md) — Implementation Plan step 6
(retire server-rendered pages, D1) and the backend half of step 7 (org switcher, D4)

**Depends on:** [phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md), complete —
`Identity`, session cookie/PAT auth, `_require_org_membership`, and the Alembic chain all exist and
this task builds on them.

**Session split:** this spec's Implementation Plan is two sessions, same pattern as
[phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md)'s task 01. This task is the
backend half — a new route plus a deletion — verifiable end-to-end with `curl`/`pytest` without
touching the frontend. [Task 02](02-entity-model-nav-and-shared-states.md) is the frontend shell
rebuild that depends on this task's route existing.

All decisions answered: D1 (retire — SPA only, [ADR 0021](../../../../../decisions/0021-retire-server-rendered-ui-spa-only.md)),
D2 (shared inbox queue), D4 (org switcher in the shell), D5 (four locations confirmed), D6 (no
per-persona rendering), D7 (this spec supersedes `dashboard-spec.md`).

---

## ⚠️ Before you start — address these first

**1. `identity.org_id` is baked into the session at mint time — there is no existing way to change
it.** `get_identity` (`agent_monitoring/api.py:320`) resolves `org_id` from the JWT session cookie
payload (`payload["org_id"]`, set once by `create_session_token` at `auth.py:157` when
`auth_callback` first signs the user in, `api.py:447`) or from `api_tokens.org_id`, fixed at PAT
mint time. An org switcher is not a client-side URL change — the cookie itself must be re-minted
for the target org, or every subsequent `/api/*` call keeps returning the old org's data regardless
of what the UI shows. This is why the spec plan's API Contract now names one new route
(`POST /api/session/switch-org`) instead of the "no new routes" text it originally had.

**2. The new route only applies to cookie sessions, never PATs.** A bearer PAT is already minted
per-org (`api_tokens.org_id`) — that's spec 07's model (device/extension holds one PAT per org it
talks to), not something this route changes. Reject the switch outright if `identity.auth_source !=
"cookie"` (403 — "PAT sessions don't switch org, mint a token for the target org instead"), and
never accept it in `local` mode either (`identity.auth_source == "local"` — there is exactly one
org, `LOCAL_ORG_ID`; switching is meaningless there and must 403, not silently no-op).

**3. Verify membership before re-minting — do not trust the request body's `org_id`.** Reuse
`_require_org_membership(conn, identity, org_id)` (`api.py:218`) exactly as the existing
`/api/orgs/{org_id}/...` routes do — 404 if the target org doesn't exist, 403 if the caller isn't a
member. Only after that check succeeds does the new cookie get minted with the new `org_id`.

**4. CSRF applies here like every other cookie-authenticated mutation.** This route changes session
state, so it goes through `require_csrf_header` (`api.py:377`), not `get_identity` alone — same
dependency `/api/orgs/{org_id}` (`PATCH`, `api.py:491`) already uses.

**5. Retiring the server-rendered pages is a deletion, not a redirect-and-keep.** Delete, don't
comment out or 404-stub:
   - Routes at `api.py:855` (`GET /`), `866` (`GET /runs/{run_id}`), `889` (`GET /approvals`), `901`
     (`POST /ui/approvals/{id}/approve`), `912` (`POST /ui/approvals/{id}/reject`) — all five, and
     the comment block above them (`api.py:850-853`).
   - `agent_monitoring/templates/` (all four files: `base.html`, `run_list.html`,
     `run_detail.html`, `approvals.html`) and the `Jinja2Templates(...)` setup at `api.py:271`
     (`templates = Jinja2Templates(...)`) plus its import at `api.py:13`.
   - Check for a `TEMPLATES_DIR` constant near `SPA_DIST_DIR` (`api.py:232`) and remove it too if it
     has no other reader.
   - Leave [phase-b/06](../../../phase-b/06-web-ui-v1/spec-plan.md)'s spec plan itself untouched —
     it's a review baseline (what shipped, historically), not something this task edits.

**6. `GET /` needs a replacement, not a 404.** With the Jinja2 route gone, hitting `/` should reach
the product, not an empty response. Add a plain redirect: `GET /` → `RedirectResponse(url="/app")`.
Do not move the SPA's mount point itself from `/app` to `/` — that changes the `basename="/app"`
`BrowserRouter` contract in `App.tsx` and the Vite `base` config together, which is a larger,
unrelated blast radius for a spec that touches no asset pipeline.

**7. `docs/status/backend-ui.md` and `docs/constitution/product/map/05-surface-map.md` § *Server-
rendered UI and SPA* both describe the routes this task deletes.** Reconciling them is this task's
own close-out (A3/A4), not deferred to task 02.

**8. Re-check the baseline.** `uv sync --extra dev --extra monitoring && uv run pytest` before your
first edit. Record the count — spec 03's session left it at 81 passed; confirm, don't assume.

---

## Steps

1. **`POST /api/session/switch-org`.** New route in `agent_monitoring/api.py`, placed near the other
   `/api/orgs/...` routes (after `api_update_org`, `api.py:491`, is a reasonable spot — same
   membership-check shape). Body: `{"org_id": str}` (a small Pydantic model, matching
   `OrgUpdateRequest`'s pattern). Handler:
   - `identity: Identity = Depends(require_csrf_header)`.
   - If `identity.auth_source != "cookie"`: `403`, detail explaining PATs don't switch this way.
   - `_require_org_membership(conn, identity, body.org_id)` — propagates its own 404/403.
   - Mint a fresh CSRF value and session token the same way `auth_callback` does
     (`auth.new_csrf_token()`, `auth.create_session_token(auth_config, identity.user_id,
     body.org_id, csrf_value)`), set both cookies with the same flags `api.py:449-464` uses, and
     return the new `Me` shape (reuse whatever `api_me`, `api.py:387`, already builds — call its
     logic or inline the equivalent, not a third representation).
2. **Delete the five server-rendered routes** (`api.py:855,866,889,901,912`) and their leading
   comment block.
3. **Delete `agent_monitoring/templates/`** and the `Jinja2Templates` setup/import (`api.py:13,271`,
   plus `TEMPLATES_DIR` if present).
4. **Add the `GET /` → `/app` redirect** where the deleted `ui_run_list` route used to be.
5. **Reconcile docs:** `docs/status/backend-ui.md`'s route list, and
   `docs/constitution/product/map/05-surface-map.md` § *Server-rendered UI and SPA* — mark the four
   Jinja2 routes and `POST /ui/approvals/...` gone, add `POST /api/session/switch-org` to the map's
   route table, note the `GET /` redirect.

---

## Evaluation Criteria

- [ ] `curl -i http://localhost:8000/` (server running, `hosted` or `local` mode) returns a redirect
      to `/app`, not HTML from a Jinja2 template
- [ ] `GET /runs/{id}`, `GET /approvals` (no `/api` prefix) return 404 — the routes are gone, not
      just unlinked
- [ ] `agent_monitoring/templates/` no longer exists; `grep -r Jinja2Templates agent_monitoring/`
      returns nothing
- [ ] A cookie-authenticated caller who is a member of two orgs: `POST /api/session/switch-org` with
      the second org's id returns `200`, and the **new** session cookie's decoded `org_id` (verify
      via `auth.decode_session_token`) is the second org's id; a subsequent `GET /api/runs` with the
      new cookie returns that org's runs, not the first org's
- [ ] The same call with an org the caller is **not** a member of → `403`; with a nonexistent org id
      → `404`
- [ ] The same call made with a bearer PAT instead of a cookie → `403` (PATs don't switch)
- [ ] The same call in `local` mode → `403` (nothing to switch)
- [ ] Omitting the `X-CSRF-Token` header on the switch call → `403`, matching every other
      cookie-mutation route
- [ ] `uv run pytest` passes at the pre-change baseline count or higher
