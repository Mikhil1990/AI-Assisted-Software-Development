# Spec Plan — Recommendations as a Distinct Record Type

**Unit:** [S4](../../../../roadmap/unit-catalog.md#s4--recommendations-as-a-distinct-record-type) · **Track S — Stakeholder graph** · **Stream:** `stakeholder-sync`
**Status:** `built` · 2026-08-30 · unit S4 · [ADR 0062](../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md). Combined Mode A + Mode B in one session (the phase-b/19/20 precedent — a trivial deterministic slice whose product decisions were already carried by [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)). `recommendations` table (Alembic `0021`), `POST｜GET /api/approvals/{id}/recommendations`, `recommendations` map on `GET /api/dossiers/{id}`, a distinct SPA block per gate. `pytest 161 → 165` (+4 tests, K7 approved up front); frontend `tsc -b && vite build` clean. **Unverified:** the in-app multi-account walkthrough — same live-OIDC-deployment gap as S3/S6.

---

## Start here

**What this spec does.** Adds *recommendations* — advice any org member can attach to a
pending decision. A recommendation is input, never a signature: it is stored in its own
table, rendered separately from a sign-off, and is structurally incapable of satisfying a
gate.

**Why it exists.** [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
narrowed decision *rights* to one assigned person, and made that tolerable by opening
*visibility* and *recommendation* to the whole org. Its consequence line: *"A new record
type is needed: recommendations. Distinct from approvals, attached to a pending decision,
authored by anyone, never closing anything."* This spec builds exactly that.

**The decisions are all closed** (§ Verified Decisions, [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md),
[ADR 0062](../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md)).
In particular:

- storage is a **new `recommendations` table**, not an `approvals.type` (VD1 / ADR 0062);
- **any org member** may recommend — membership is the only check (VD2 / ADR 0037);
- a recommendation on an **already-resolved** decision is `409` (VD3 / ADR 0062);
- **independent of S1/S3** — persona-slot assignment is untouched (VD4).

| Task | Session ends with | Stream | State |
|---|---|---|---|
| [01 — recommendations table, routes, SPA block](tasks/01-recommendations-record-type.md) | `recommendations` table + store helpers (both backends, re-exported); `POST｜GET /api/approvals/{id}/recommendations`; `recommendations` on the dossier detail response; a distinct `RecommendationsBlock` per gate in `Dossier.tsx`. `uv run pytest` green at/above baseline; frontend build clean. | `stakeholder-sync` | ✅ built 2026-08-30 (`pytest 165`) |

**One task.** The table, the two routes and the one SPA control are a single reviewable
change — splitting them would separate the route from its only reader.

**Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest` → **161 passed**
(2026-08-30, inherited from R3 / phase-b/20). After: **165 passed**.

---

## Review Notes

Read these now, not at review time.

1. **The "recommendation never satisfies a gate" guarantee is structural, not a filter.**
   It holds because the resolution path (`_approve_dossier_gate`, `_maybe_open_closing_gate`,
   `GET /api/approvals`) scans `approvals` and the recommendations live in a different
   table. Do not "help" by adding a `WHERE type != 'recommendation'` anywhere — there is
   nothing to filter, and adding one implies recommendations could otherwise leak in.
2. **`409`, not `422` or `200`, for a resolved decision.** A resolved approval is a
   record; advice cannot accrete under it (ADR 0062 rejected alt). The status code
   matches `approve_approval`'s own "not pending" `ValueError` → `409`.
3. **`404` (not `403`) when the approval is not the caller's org's.** `db.get_approval`
   is org-scoped; a miss is indistinguishable from "no such id" and must stay that way —
   no cross-org existence leak.
4. **The SPA block renders for any member, but the *input* only when the gate is
   `pending`.** A resolved gate shows its recommendations (history) with no textarea.
5. **`author_email` is nullable and display-only.** Resolve the name from the members
   roster (`membersById`) first, fall back to the email, then the raw `user_id` — the
   same `memberName` helper the assignee line uses.
6. **No new `approvals` column, no `patch_data` use.** The `approvals.patch_data`
   resume-point contract ([map/04](../../../../constitution/product/map/04-data-contracts.md) §4)
   is untouched.

---

## Problem

After [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md),
only the assigned person can sign a decision. That is deliberately narrow — and ADR 0037
made it acceptable by promising two things the code did not yet have: open display (built
by S1 task 03) and **open recommendation** (this spec). Without it, a security engineer or
domain expert with load-bearing context on a decision has no channel short of being made
the official approver.

`approval-model.md` already names this as the `payload`/`thread` gap: "there is no way to
attach a comment, a counter-proposal, or supporting evidence to an approval."

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `db.get_approval(conn, org_id, approval_id)` | `db_sqlite.py` / `db_postgres.py` | Org-scoped existence check — `404` on miss, and the source of the `pending` check |
| `require_csrf_header` → `Identity` | `agent_monitoring/api.py` | The `POST` route's dependency (bearer PAT or cookie+CSRF) |
| `get_identity` | `agent_monitoring/auth.py` | The `GET` route's dependency (any member) |
| `gate_approvals` list in `api_get_dossier` | `agent_monitoring/api.py` ~L2475 | The set of approval ids to attach `recommendations` to |
| `memberName` / `membersById` | `Dossier.tsx` | Resolving `author_user_id` to a display name |
| `request()` + CSRF cookie handling | `frontend/src/api.ts` | `addRecommendation` |

---

## API Contract

**`POST /api/approvals/{approval_id}/recommendations`** — new. Any org member,
CSRF-protected. Body `{body: string}` (non-empty after strip, else `422`).
Responses: `200 {id, approval_id, author_user_id, author_email, body}` · `404` approval
not the caller's org's · `409` the decision is not `pending`.

**`GET /api/approvals/{approval_id}/recommendations`** — new. Any member. `404` if the
approval is not the caller's. Returns `Recommendation[]` oldest-first.

**`GET /api/dossiers/{dossier_id}`** — unchanged shape plus a `recommendations` field:
`{approval_id: Recommendation[]}` for the dossier's gate approvals, member-open like
`claims` / `auto_delegations`.

No change to `POST /api/approvals/{id}/approve|reject` — the resolution path does not read
`recommendations`.

---

## Data Changes

**`recommendations`** — new table, Alembic revision `0021_recommendations`:
`id` PK · `approval_id` (FK-shaped) · `tenant_id` (`NOT NULL`) · `author_user_id`
(`NOT NULL`) · `author_email` (nullable) · `body` (`NOT NULL`) · `created_at` (`NOT NULL`).
Index `ix_recommendations_approval_id`. Additive only — no change to `approvals`,
`dossiers`, or `claims_json`.

---

## Implementation Plan

| # | Step | Task |
|---|---|---|
| 1 | Alembic `0021_recommendations` — `op.create_table` + `op.create_index`; downgrade drops both. Round-trip on SQLite. | 01 |
| 2 | `db_sqlite.py` + `db_postgres.py`: `create_recommendation(conn, approval_id, tenant_id, author_user_id, author_email, body) -> str` and `list_recommendations(conn, approval_id) -> list[dict]` (oldest-first). Re-export both from `db.py`. | 01 |
| 3 | `api.py`: `RecommendationCreateRequest{body: str}`; `POST /api/approvals/{id}/recommendations` (`require_csrf_header`, strip+`422`, org-scoped `get_approval`+`404`, `pending`+`409`, `create_recommendation`); `GET /api/approvals/{id}/recommendations` (`get_identity`, `404`, `list_recommendations`). | 01 |
| 4 | `api.py`: add `recommendations` (`{approval_id: [...]}` for `gate_approvals`) to the `api_get_dossier` response. | 01 |
| 5 | `frontend/src/types.ts`: `Recommendation` interface; `recommendations: Record<string, Recommendation[]>` on `Dossier`. `api.ts`: `addRecommendation(approvalId, body)`. | 01 |
| 6 | `Dossier.tsx`: `RecommendationsBlock` component — lists the gate's recommendations distinctly ("💬 Recommendation", author, timestamp, italic body) and, when the gate is `pending`, a textarea + "Add recommendation" for any member. Rendered in `SectionRow` for every gate. | 01 |
| 7 | Tests (K7 — confirmed with the user): member POSTs → `200` + own-table persistence; empty body → `422`; missing / other-org approval → `404`; three recommendations leave the gate `pending` and section un-ratified; recommendation on a resolved decision → `409`. | 01 |
| 8 | `map/04-data-contracts.md` (new table), `map/05-surface-map.md` (two routes + dossier field), `product/approval-model.md` (the payload/thread gap narrows). | 01 |
| 9 | Close-out: `docs/status/phase-b-implementation-log.md` entry; `docs/status/stakeholder-sync.md` dated entry; ADR 0062; flip this Status line; `specs/README.md` / `unit-catalog.md` / `CLAUDE.md §8` regenerate on Stop. | 01 |

---

## Decisions Required Before Implementation

**All answered.** ADR 0037 carried the product shape; the storage seam is
[ADR 0062](../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md).
Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~New `recommendations` table, or an `approvals.type`?~~ | **RESOLVED** — new table; a recommendation must be structurally unable to satisfy a gate (VD1; ADR 0062) |
| 2 | ~~Who may recommend?~~ | **RESOLVED** — any org member; membership is the only check (VD2; ADR 0037) |
| 3 | ~~Recommend on an already-resolved decision?~~ | **RESOLVED** — `409`; advice on a closed call has no effect (VD3; ADR 0062) |
| 4 | ~~Does S4 depend on S1/S3?~~ | **RESOLVED** — no; persona-slot assignment is untouched (VD4; unit-catalog S4) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **Recommendations are a dedicated `recommendations` table**, not an `approvals.type` value. Every gate-resolution path scans `approvals`; a separate table makes "a recommendation can never close a decision" true by construction rather than by a filter every call site must remember. No new `approvals` column, `patch_data` untouched. | User (delegated — ADR 0062, trivial deterministic slice) | 2026-08-30 |
| VD2 | **Any current org member may POST a recommendation** to a pending decision — not just the assigned approver. Membership is the only authorization check, mirroring `GET /api/orgs/{id}/members` being member-open. This is the "open recommendation" half of what makes ADR 0037's narrow decision right tolerable. | ADR 0037 | 2026-08-30 |
| VD3 | **A recommendation on a non-`pending` decision is `409`.** A resolved decision is a record; letting advice accrete under it invites "I said so at the time" confusion. Matches `approve_approval`'s own not-pending → `409`. | User (delegated — ADR 0062) | 2026-08-30 |
| VD4 | **S4 is independent of S1/S3.** It touches neither `claims_json` nor the assignment route nor `_require_assigned_or_substitute`. A recommendation carries no authority, so no role or slot concept is involved. | unit-catalog S4 entry | 2026-08-30 |
| VD5 | **Tests are added** (K7 — user approved up front). One module `tests/agent_monitoring/test_recommendations.py`, five cases, matching the S3/S6 precedent. | User | 2026-08-30 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | One additive table, two routes, one store-helper pair, one SPA block. No change to any existing route contract or the `approvals` schema. |
| **Storage seam ([ADR 0007](../../../../decisions/0007-storage-is-a-single-module-with-a-backend-router.md))** | `create_recommendation` / `list_recommendations` paired across `db_sqlite.py` / `db_postgres.py`, re-exported from `db.py`. No direct SQL in `api.py`. |
| **[ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)** | Builds the "anyone may recommend; one person decides" mechanism the ADR promised and its explicit "new record type is needed" consequence. |
| **[ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)** | No LLM anywhere in this path — a recommendation is a plain human write. |
| **HITL model** | A recommendation is input, never a ratification; the assigned human (or admin substitute) still decides every gate. |
| **Verification** | Done-conditions are TestClient status codes and `pytest` / frontend build — external signal only. The key invariant ("recommendation alone leaves the decision `pending`") is a test. |

---

## Success Criteria

- [x] `uv run pytest` baseline recorded (161) and reported after (165)
- [x] Any org member (not the assigned approver) POSTs a recommendation to a pending decision → `200`; it is stored in `recommendations`, not `approvals`
- [x] Empty body → `422`; missing approval / other-org approval → `404`; recommendation on a resolved decision → `409`
- [x] Three recommendations on a `feature_scope` gate leave it `status: "pending"` and section `01` not `ratified`; `GET /api/dossiers/{id}` still `status: "open"`
- [x] `GET /api/dossiers/{id}` carries `recommendations` keyed by approval id, separate from `approvals`
- [x] `Dossier.tsx` renders a recommendation as a distinct "💬 Recommendation" block, not a sign-off line; the add-input shows only while the gate is pending
- [x] `map/04` + `map/05` + `approval-model.md` reconciled; ADR 0062 written
- [x] `uv run pytest` at/above baseline; frontend `tsc -b && vite build` clean
