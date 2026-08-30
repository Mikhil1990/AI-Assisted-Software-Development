# Task 01 — recommendations table, routes, SPA block

**Spec:** [phase-b/26](../spec-plan.md) · **Unit:** S4 · **Stream:** `stakeholder-sync` · **Mode B**
**State:** ✅ built 2026-08-30 (`pytest 165`, frontend build clean)

---

## ⚠️ Before you start

- Read the spec plan's **§Start here** and **§Review Notes** in full — the six notes each
  pass a naive reading of the criteria.
- The product decision is **already closed** by [ADR 0037](../../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md);
  the storage seam is [ADR 0062](../../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md).
  Do not re-open "table vs. type" — the table is the decision, and the rejected branch
  (an `approvals.type`) is named in ADR 0062.
- Record the baseline first: `uv sync --extra dev --extra monitoring && uv run pytest` →
  expect **161 passed**. Say so if it differs.
- **Do not touch** `claims_json`, `POST /api/dossiers/{id}/assignments`, or
  `_require_assigned_or_substitute` — S4 is independent of S1/S3 (VD4).
- K7: the test module is **approved** (VD5) — write it, don't ask again.

---

## Steps

1. **Migration** `agent_monitoring/migrations/versions/0021_recommendations.py` —
   `down_revision = "0020_dossier_persona_delegations"`. `op.create_table("recommendations", …)`
   with `id` PK, `approval_id`, `tenant_id`, `author_user_id`, `author_email` (nullable),
   `body`, `created_at`; then `op.create_index("ix_recommendations_approval_id", …)`.
   `downgrade` drops index then table. Verify a SQLite upgrade→downgrade→upgrade round-trip.

2. **Store helpers** — in `db_sqlite.py` and `db_postgres.py`:
   - `create_recommendation(conn, approval_id, tenant_id, author_user_id, author_email, body) -> str`
     — `uuid4` id, `_now()` timestamp, `INSERT`, `commit`, return id.
   - `list_recommendations(conn, approval_id) -> list[dict]` — `ORDER BY created_at`.
   Add both to **both** import blocks in `db.py` (alphabetical position).

3. **`api.py` model** — `class RecommendationCreateRequest(BaseModel): body: str`.

4. **`POST /api/approvals/{approval_id}/recommendations`** (`Depends(require_csrf_header)`):
   `body.body.strip()` → `422` if empty; `db.get_approval(conn, identity.org_id, approval_id)`
   → `404` if `None`; `approval["status"] != "pending"` → `409`;
   `db.create_recommendation(conn, approval_id, identity.org_id, identity.user_id or "unknown", identity.email, text)`;
   return `{id, approval_id, author_user_id, author_email, body}`.

5. **`GET /api/approvals/{approval_id}/recommendations`** (`Depends(get_identity)`):
   org-scoped `get_approval` → `404`; return `db.list_recommendations(conn, approval_id)`.

6. **Dossier detail** — in `api_get_dossier`, add
   `"recommendations": {a["id"]: db.list_recommendations(conn, a["id"]) for a in gate_approvals}`
   to the returned dict.

7. **Frontend types** — `Recommendation` interface in `types.ts`;
   `recommendations: Record<string, Recommendation[]>` on `Dossier`.

8. **`api.ts`** — `addRecommendation(approvalId, body)` → `POST` with JSON `{body}`.

9. **`Dossier.tsx`** — `RecommendationsBlock({gate, recommendations, membersById, onAction})`:
   maps each recommendation to a "💬 Recommendation" `settings-row` (author via
   `memberName`, `formatDateTime`, italic `body`); "No recommendations yet." when empty;
   when `gate.status === "pending"`, an `<input>` + "Add recommendation" button calling
   `addRecommendation` then `onAction`. Render it in `SectionRow` for every `gate`.

10. **Tests** — `tests/agent_monitoring/test_recommendations.py`, reusing the
    `_mint_pat` / `_seed_dossier_with_scope_gate` helpers from
    `test_org_admin_enforcement.py`:
    - a plain member POSTs → `200`, body stripped, row in `recommendations`, `GET` lists it;
    - empty body → `422`; `nonexistent` approval → `404`; other-org PAT → `404`;
    - three recommendations → gate `pending`, section `01` not `ratified`, dossier `open`,
      `GET /api/dossiers/{id}` `recommendations[gate]` has 3, all `approvals` still `pending`;
    - approve the gate as admin, then recommend → `409`.

11. **Docs** — `map/04` (new table row after `dossier_persona_delegations`), `map/05`
    (two routes in the JSON API table + the dossier `recommendations` field), `approval-model.md`
    (payload/thread gap narrows). Implementation-log + stakeholder-sync entries. Flip the
    spec Status line to `built`.

---

## Evaluation Criteria (measured)

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` → `161 passed` before first edit |
| 2 | Migration round-trips | `alembic upgrade head` → `downgrade 0020_…` → `upgrade head` all exit 0; `PRAGMA table_info(recommendations)` lists the 7 columns |
| 3 | Member may recommend | `POST /api/approvals/{gate}/recommendations` with a `role="member"` PAT → `200`; `db.list_recommendations` returns the row; `db.get_approval(...)["type"] == "feature_scope"` (not a recommendations row in `approvals`) |
| 4 | Input validation | empty body → `422`; unknown id → `404`; other-org PAT → `404` |
| 5 | Gate unaffected | after 3 POSTs: `db.get_approval(...)["status"] == "pending"`; `sections["01"] != "ratified"`; `GET /api/dossiers/{id}` → `status: "open"`, `len(recommendations[gate]) == 3` |
| 6 | Resolved decision | approve the gate, then `POST …/recommendations` → `409` |
| 7 | SPA | `tsc -b && vite build` clean; `RecommendationsBlock` renders distinctly from `resolverLabel` |
| 8 | Suite | `uv run pytest` → `165 passed` |

---

## Result (2026-08-30)

All eight criteria met. `pytest 161 → 165` (`tests/agent_monitoring/test_recommendations.py`,
4 test functions / 5 assertions-groups). Frontend `tsc -b && vite build` clean. Migration
`0021` round-trip verified on SQLite. ADR 0062 written. `map/04`, `map/05`,
`approval-model.md` reconciled.

**Unverified:** the in-app multi-account walkthrough — needs a live OIDC deployment with
two accounts, the same gap noted for S3/S6. The route-level behaviour (any member can
POST; gate stays pending) is covered end-to-end through the real API by the pytest module.
