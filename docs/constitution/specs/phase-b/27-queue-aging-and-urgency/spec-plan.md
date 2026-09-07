# Spec Plan — Queue Aging, Colour Bands, and Urgency With a Stated Reason

**Unit:** [S5](../../../../roadmap/unit-catalog.md#s5--queue-aging-colour-bands-urgency-with-a-stated-reason) · **Track S — Stakeholder graph** · **Stream:** `stakeholder-sync`
**Status:** `built` · 2026-08-30 · unit S5 · Combined Mode A + Mode B in one session (the phase-b/19/20/26 precedent — a deterministic, no-LLM slice whose product decisions are already carried by [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s 2026-08-27 amendment). Three additive `approvals` columns (Alembic `0022`), `age_days` on `GET /api/approvals`, `POST /api/approvals/{id}/urgency` (reason required → `400`), urgency fields + age band rendered in `Approvals.tsx`. `pytest 177 → 182` (+5 tests, K7 approved up front); frontend `tsc -b && vite build` clean. **Unverified:** the in-app multi-account walkthrough — same live-OIDC-deployment gap as S3/S4/S6. *(Line reordered 2026-09-07: the rollup's Status grammar reads the unit tag only when a `·` separator follows it — the previous "unit S5. Combined…" form left the tag inside the prose group and S5's row silently dropped out of `unit-catalog.md`'s generated table.)*

---

## Start here

**What this spec does.** Makes the approval queue's health legible:

1. Every queue row reports **`age_days`** — whole days since `approvals.created_at` — and the
   SPA paints it into a **colour band** (fresh / aging / stalled).
2. **A stakeholder other than the item's assignee can raise its urgency**, and only with a
   **written reason** — `POST` without one is `400`. The reason and the raiser are persisted
   and shown next to the flag.

There is **no self-declared priority field**. Urgency is always *another* stakeholder plus a
stated reason ([ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
amendment: *"a named person marks another person's pending item as urgent and says why"*).

**No LLM anywhere in this path** ([ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)):
age, bands, sort order and the urgency flag are all computable from `approvals` rows and
their timestamps. Routing this through a model would make a queue that must be trustworthy
depend on a component that is not (ADR 0035 amendment, *"Which agent runs this"*).

**The decisions are all closed** (§ Verified Decisions; [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
amendment). In particular:

- age unit is **days**, and it is **colour-banded** (VD1);
- urgency is raised **by another stakeholder, with a reason** — never self-declared (VD2);
- storage is **three additive columns on `approvals`**, not a side table (VD3) — a property
  of the queue item, mirroring how S2 added `assigned_to` ([phase-b/14](../14-per-person-approval-queue/spec-plan.md));
- **colour bands are a display concern** — the API returns `age_days` + the urgency fields;
  the SPA maps them to bands (VD4);
- **independent of S2** (`assigned_to`) — this reads `assigned_to` if present but does not
  require it, couple to it, or change its contract (VD5).

| Task | Session ends with | Stream | State |
|---|---|---|---|
| [01 — urgency columns, age_days, urgency route, SPA bands](tasks/01-queue-aging-and-urgency.md) | `approvals.urgency_raised_by｜urgency_reason｜urgency_raised_at` (Alembic `0022`, both backends); `age_days` on every `GET /api/approvals` row; `POST /api/approvals/{id}/urgency` (`400` no reason, `403` own item, `404`, `409` resolved); `Approvals.tsx` age band + urgency banner + raise-urgency control. `uv run pytest` green at/above baseline; frontend build clean. | `stakeholder-sync` | ✅ built 2026-08-30 (`pytest 182`) |

**One task.** The columns, the derived field, the one new route and the one SPA surface are a
single reviewable change — the route has exactly one reader.

**Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest` → **177 passed**
(2026-08-30, inherited from Track S / phase-b/26 + follow-ons). After: **182 passed**.

---

## Review Notes

Read these now, not at review time.

1. **"Age is computed, never stored."** There is **no new timestamp column** for age —
   `age_days` is derived from the existing `approvals.created_at` on every read. Do not add
   an `age_days` column or a nightly job; a stored age is wrong the moment it is written.
2. **`400`, not `422`, for a missing reason.** The done-condition names `400` explicitly.
   Strip the body; empty → `HTTPException(400)`. (This differs from S4's `422` for an empty
   recommendation body — follow the unit's own contract.)
3. **"Another stakeholder" = not the assignee.** The guard is
   `identity.user_id is not None and identity.user_id == approval["assigned_to"]` → `403`.
   When `assigned_to` is `NULL` (patch / PR / guardrail gates have no assignee) there is no
   owner to protect and any org member may raise urgency. This is the whole of the
   "no self-declared priority" rule — do not also add a `priority` field or accept one.
4. **Urgency is a live-queue signal, so a resolved item is `409`.** You cannot mark an
   already-decided approval urgent — it is a record, not a pending ask. Matches S4's `409`.
5. **The bands are display constants, tunable without an ADR or a migration.** They live in
   `Approvals.tsx` (`ageBand()`), not in the API. Exact thresholds (VD1): `fresh` = 0–2 days,
   `aging` = 3–6 days, `stalled` = ≥ 7 days. ADR 0035's "eleven days" example sits well inside
   `stalled`.
6. **`urgency_raised_by` stores the raiser's `user_id`; display resolves it.** Nullable,
   display-only. The SPA shows the reason prominently and the raiser by name where the
   members roster has it, else the raw id — do not block the write on name resolution.
7. **No change to any existing route contract.** `GET /api/approvals` gains a field; nothing
   is removed or reshaped. `list_approvals`, `get_approval`, `approve`/`reject` are untouched.
   `SELECT *` already carries the three new columns onto the dossier-detail approvals for
   free — no `Dossier.tsx` change is in scope, but the data is there for a later unit.
8. **No LLM, no `patch_data`.** The `approvals.patch_data` resume-point contract
   ([map/04](../../../../constitution/product/map/04-data-contracts.md) §4) is not touched.

---

## Problem

[ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
made each stakeholder's queue their working surface and its 2026-08-27 amendment said the
queue *"has to communicate state at a glance rather than list rows"*: **age in days,
colour-banded**, and **urgency raised by another stakeholder with a reason**. The built
queue (`GET /api/approvals` → `Approvals.tsx`) shows neither. A decision nobody has looked at
for eleven days — the thing the platform exists to surface — is invisible, and there is no
way for a colleague to say "this one is blocking me, here is why."

The amendment is explicit that this is **not** agent work: it is deterministic platform
logic in `agent_monitoring`, alongside the existing approvals API.

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `db.list_approvals(conn, org_id, status, assigned_to)` | `db_sqlite.py` / `db_postgres.py` | The queue rows `age_days` is computed onto |
| `db.get_approval(conn, org_id, approval_id)` | both backends | Org-scoped existence check (`404`) + the `status` / `assigned_to` reads for the urgency route |
| `require_csrf_header` → `Identity` | `agent_monitoring/api.py` | The `POST /urgency` dependency (bearer PAT or cookie + CSRF) |
| `resolve_approval` column-add pattern | `0015_approvals_assigned_to` | Plain `add_column` on both dialects — no `CHECK`, no SQLite table-recreate |
| `ApprovalCard` / `STATUS_TABS` | `Approvals.tsx` | Where the age band + urgency banner + raise control render |
| `relativeTime` / `formatDateTime` | `frontend/src/format.ts` | Rendering `urgency_raised_at` |
| `request()` + CSRF cookie handling | `frontend/src/api.ts` | `raiseUrgency` |

---

## API Contract

**`GET /api/approvals`** — unchanged shape **plus** an `age_days: int` field on every row
(whole days since `created_at`, floored at 0). Also carries the three urgency columns
(`urgency_raised_by`, `urgency_reason`, `urgency_raised_at` — `null` unless raised).

**`POST /api/approvals/{approval_id}/urgency`** — new. Any org member **except the item's
assignee**, CSRF-protected. Body `{reason: string}` (non-empty after strip, else **`400`**).
Responses: `200` (the updated urgency fields) · `400` empty/missing reason · `403` the caller
is the item's `assigned_to` · `404` approval not the caller's org's · `409` the decision is
not `pending`.

No change to `POST /api/approvals/{id}/approve|reject` or `GET /api/dossiers/{id}`.

---

## Data Changes

**`approvals`** — three additive, nullable columns, Alembic revision `0022_approvals_urgency`:
`urgency_raised_by` (Text, the raiser's `user_id`) · `urgency_reason` (Text) ·
`urgency_raised_at` (Text, ISO-8601). Plain `op.add_column` on both dialects (no `CHECK`, no
table-recreate — the `0015` pattern). No backfill. `downgrade` drops all three.

No new table, no change to `approvals.type` / `status` / `patch_data`, no change to
`dossiers` / `claims_json` / `recommendations`.

---

## Implementation Plan

| # | Step | Task |
|---|---|---|
| 1 | Alembic `0022_approvals_urgency` — `down_revision = "0021_recommendations"`; three `op.add_column`; downgrade drops all three. SQLite upgrade→downgrade→upgrade round-trip. | 01 |
| 2 | `db_sqlite.py` + `db_postgres.py`: `set_approval_urgency(conn, approval_id, raised_by, reason) -> None` — `UPDATE approvals SET urgency_raised_by=?, urgency_reason=?, urgency_raised_at=_now() WHERE id=?`, `commit`. Re-export from **both** `db.py` import blocks (alphabetical — before `set_dossier_primary_run_id`). | 01 |
| 3 | `api.py`: module-level `_age_days(created_at: str) -> int` — `(now_utc - datetime.fromisoformat(created_at)).days`, `max(0, …)`, `except (ValueError, TypeError): return 0`. | 01 |
| 4 | `api.py`: `api_list_approvals` maps each row → `{**row, "age_days": _age_days(row["created_at"])}`. | 01 |
| 5 | `api.py`: `class UrgencyRaiseRequest(BaseModel): reason: str`; `POST /api/approvals/{approval_id}/urgency` (`Depends(require_csrf_header)`): strip `reason` → `400`; org-scoped `get_approval` → `404`; `status != "pending"` → `409`; `identity.user_id and identity.user_id == approval["assigned_to"]` → `403`; `set_approval_urgency(...)`; return `{urgency_raised_by, urgency_reason, urgency_raised_at}`. | 01 |
| 6 | `frontend/src/types.ts`: add `age_days?: number`, `urgency_raised_by?: string \| null`, `urgency_reason?: string \| null`, `urgency_raised_at?: string \| null` to `Approval`. `api.ts`: `raiseUrgency(approvalId, reason)` → `POST` JSON `{reason}`. | 01 |
| 7 | `Approvals.tsx`: `ageBand(days)` → `{label, className}` (fresh 0–2 / aging 3–6 / stalled ≥7); render an age chip on `ApprovalCard`; when `urgency_raised_by` is set, an urgency banner (reason + raiser + `formatDateTime`); when pending, a "Raise urgency" reason input + button calling `raiseUrgency` then `onResolved`, surfacing the `400`/`403` message. `index.css`: `.age-band-*` + `.urgency-banner`. | 01 |
| 8 | Tests (K7 — confirmed with the user): assignee `403`; non-assignee member `200` + row persisted; empty reason `400`; other-org / unknown `404`; resolved gate `409`; `GET /api/approvals` row carries `age_days` (seed a row with a backdated `created_at`, assert `age_days >= 7`). | 01 |
| 9 | `map/04` (three columns on `approvals`), `map/05` (the new route + `age_days` on `GET /api/approvals`). Implementation-log + stakeholder-sync entries. Flip this Status line to `built`. | 01 |

---

## Decisions Required Before Implementation

**All answered.** [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
2026-08-27 amendment carries the product shape; the storage choice mirrors S2's `assigned_to`
column-add and needs no new ADR (no module seam, no new external contract beyond one additive
route — the [phase-b/14](../14-per-person-approval-queue/spec-plan.md) precedent). Kept for the
record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Age unit — days, hours, or relative text?~~ | **RESOLVED** — days, colour-banded (VD1; ADR 0035 amendment) |
| 2 | ~~Can a stakeholder raise urgency on their own item?~~ | **RESOLVED** — no; urgency is *another* stakeholder + a stated reason, never self-declared (VD2; ADR 0035 amendment) |
| 3 | ~~Side table or columns on `approvals`?~~ | **RESOLVED** — three additive columns; urgency is a property of the queue item, as `assigned_to` is (VD3; S2 precedent) |
| 4 | ~~Does the API return colour bands?~~ | **RESOLVED** — no; API returns `age_days` + urgency fields, the SPA maps to bands (VD4; ADR 0006 — display is a display concern) |
| 5 | ~~Does S5 depend on S2 (`assigned_to`)?~~ | **RESOLVED** — no; reads `assigned_to` when present, never requires it (VD5; unit-catalog S5) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **Age is shown in whole days and colour-banded.** `age_days` is derived from `approvals.created_at` on every read — no stored age, no new timestamp column for it. Bands (a display concern, VD4): `fresh` 0–2, `aging` 3–6, `stalled` ≥ 7 days — tunable in the SPA without an ADR or migration. | ADR 0035 amendment (2026-08-27) | 2026-08-30 |
| VD2 | **Urgency is raised by a stakeholder other than the item's assignee, and only with a written reason.** `POST` without a non-empty reason is `400`; the caller being the item's `assigned_to` is `403`. There is no self-declared `priority` field anywhere. The reason and the raiser's id are persisted and displayed with the flag. | ADR 0035 amendment (2026-08-27) | 2026-08-30 |
| VD3 | **Storage is three additive, nullable columns on `approvals`** (`urgency_raised_by`, `urgency_reason`, `urgency_raised_at`) via Alembic `0022`, not a side table. Urgency is a property of the one queue item, exactly as `assigned_to` (S2, revision `0015`) is — a side table would need a join on every queue read for no gain. Plain `add_column` on both dialects. | User (delegated — deterministic slice, S2 precedent) | 2026-08-30 |
| VD4 | **Colour bands are computed in the SPA, not the API.** `GET /api/approvals` returns `age_days` (integer) and the raw urgency fields; `Approvals.tsx` maps `age_days` to a band class. Keeps the deterministic split ([ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)) clean and lets the thresholds move without a backend deploy. | User (delegated) | 2026-08-30 |
| VD5 | **S5 is independent of S2.** The urgency route reads `approval["assigned_to"]` to identify "the item's owner" for the `403` guard, but works fully when it is `NULL` (any member may raise urgency on an unassigned gate), does not write it, and does not change its contract. No dependency on the per-person queue filter. | unit-catalog S5 entry | 2026-08-30 |
| VD6 | **Tests are added** (K7 — user approved up front). One module `tests/agent_monitoring/test_queue_urgency.py`, ~5 cases, matching the S3/S4/S6 precedent. | User | 2026-08-30 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Three additive columns, one derived field, one route, one store helper, one SPA surface. No new table, no change to any existing route contract. |
| **[ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)** | No LLM in this path. Age, bands, sort and the urgency flag are computed from `approvals` rows — a number a human sees, computed deterministically, never blended into prose. |
| **[ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) amendment** | Builds exactly what the 2026-08-27 amendment describes as visible behaviour: age in days, colour bands, urgency-by-another-with-a-reason — and *only* that (no routing/triage agent, per the amendment's own "deliberately, mostly none"). |
| **Storage seam ([ADR 0007](../../../../decisions/0007-storage-backend-router.md))** | `set_approval_urgency` paired across `db_sqlite.py` / `db_postgres.py`, re-exported from `db.py`. No direct SQL in `api.py`; the `age_days` derivation is pure Python on a value already selected. |
| **HITL model** | Raising urgency is a human write against another human's pending item — an API call, a record, a signal. No agent decides urgency; no automation resolves anything. |
| **Verification** | Done-conditions are TestClient status codes, `pytest`, and the frontend build — external signal only. The `400`-without-reason and `403`-own-item contracts are tests. |

---

## Success Criteria

- [x] `uv run pytest` baseline recorded (177) and reported after (182)
- [x] `GET /api/approvals` rows carry `age_days` (integer, ≥ 0), derived from `created_at`, no new timestamp column
- [x] A member who is **not** the item's assignee `POST`s `/urgency` with a reason → `200`; `urgency_raised_by` / `urgency_reason` / `urgency_raised_at` persisted on the `approvals` row
- [x] `POST /urgency` with an empty / missing reason → **`400`**
- [x] The item's `assigned_to` user `POST`ing `/urgency` → `403`; unknown / other-org approval → `404`; resolved decision → `409`
- [x] No `priority` field anywhere; urgency is always another stakeholder + a stated reason
- [x] `Approvals.tsx` renders `age_days` inside a colour band (`fresh` 0–2 / `aging` 3–6 / `stalled` ≥ 7) and shows the urgency reason + raiser alongside the flag
- [x] No LLM anywhere in the path; `map/04` + `map/05` reconciled
- [x] `uv run pytest` at/above baseline; frontend `tsc -b && vite build` clean
