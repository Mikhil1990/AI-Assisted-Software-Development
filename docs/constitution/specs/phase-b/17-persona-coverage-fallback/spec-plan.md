# Spec Plan — Persona Coverage Fallback: Admin-Enabled Auto

**Unit:** [S6](../../../../roadmap/unit-catalog.md#s6--persona-coverage-fallback-consultant-then-admin-enabled-auto) · **Track S — Stakeholder graph** · **Stream:** `stakeholder-sync`
**Status:** `built` · 2026-08-30 · unit S6 · tests 152 · [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) (implements ADR 0038 tier 3). **Closes the S1 → S3 → S6 chain.** All three tasks built in one session: migration `0020_dossier_persona_delegations` (both backends), admin-only `POST｜DELETE /api/dossiers/{id}/auto-delegations` + `auto_delegations` on `GET`, the `agent-cli auto-persona-decision` job (fail-closed, resolves through `approve_approval`/`reject_approval` as the enabling admin), the two enqueue triggers, and the `Dossier.tsx` auto toggle + distinct auto-resolution render. `pytest` 147 → 152; frontend build clean. Tier 2 (paid consultant) and third-party delegation **deferred with a record** (ADR 0053 §1). Auto covers the three approvals-backed gates only; sections 11/12 deferred (ADR 0053 §3). Unverified: live Postgres, a real LLM provider call (stub only), the in-app two-account walkthrough.

---

## Start here

**What this spec does.** Builds **tier 3** of ADR 0038's persona coverage fallback: an org admin turns
a persona slot to **auto** for one Feature Dossier, and from then on a covered gate for that persona
is resolved from a SOTA model's recommendation, **under a standing delegation the admin signed** —
attributed to the admin, recorded, and rendered visibly differently from a human sign-off.

**Why it exists.** [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
keeps a stakeholder attached to a feature for its whole life; its failure mode is "the person is not
there". S3 built tier 1b (the admin substitutes). S6 builds the last tier — for when no suitable
human, admin included, will act, and the admin has judged that AI can carry this particular decision
on this particular feature.

**The decisions are all closed** (§ Verified Decisions and [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)).
Do not re-open them. In particular:

- **the consultant tier (ADR 0038 tier 2) is not in this unit** (VD1) — do not build or stub it; the
  practical order is assigned → admin substitute → auto;
- **auto is a standing delegation in its own table** `dossier_persona_delegations` (VD2) — **not** a
  `claims_json` sentinel; one migration, `0020`;
- **auto covers `feature_scope` / `feature_spec` / `test_coverage` only** (VD3); sections 11/12 are
  deferred with a record;
- **a background job** (`agent-cli auto-persona-decision`) produces the recommendation and resolves
  the gate **through the same `approve_approval` / `reject_approval` path a human uses** (VD4);
- **fail-closed** — a model error leaves the gate pending, never approves or rejects (VD4);
- `resolved_by` = the enabling admin; **auto-ness is read from `patch_data.auto == true`** (VD5) — no
  `resolved_via` column;
- the admin may enable/disable auto **freely, with no precondition** (VD6; ADR 0053 §6).

| Task | Session ends with | Stream | State |
|---|---|---|---|
| [01 — delegation table, migration, enable/disable routes](tasks/01-delegation-store-and-routes.md) | `0020_dossier_persona_delegations` on both backends; `db` helpers `set_persona_delegation` / `delete_persona_delegation` / `list_persona_delegations`; `POST /api/dossiers/{id}/auto-delegations` + `DELETE …/{persona}` (admin-only); `GET /api/dossiers/{id}` returns `auto_delegations`. No model call yet. `uv run pytest` green at/above baseline. | `stakeholder-sync` | ✅ built 2026-08-30 |
| [02 — the `auto-persona-decision` job and its triggers](tasks/02-auto-decision-job.md) | `agent-cli auto-persona-decision` builds a recommendation via `LLMClient`, writes it to the approval payload, resolves the gate through `approve_approval` / `reject_approval`; **fail-closed**. Enqueued when auto is enabled (for each pending covered gate) and when a covered gate opens under an active delegation. | `stakeholder-sync` | ✅ built 2026-08-30 |
| [03 — `Dossier.tsx` auto state and the distinct resolution render](tasks/03-dossier-auto-ui.md) | The per-persona assignee control gains an admin-only **"Auto (enabled by ‹admin›)"** state; a gate resolved under auto renders distinctly from "(substitute)" and from a normal sign-off (shows the model rationale). Frontend typecheck/build passes. | `stakeholder-sync` | ✅ built 2026-08-30 |

**Three tasks.** 01 is schema + routes, verifiable with `pytest` + TestClient status codes before any
model call exists. 02 adds the job and depends on 01's delegation store. 03 is the SPA change and
depends on 01's `auto_delegations` response field and 02's payload shape. Splitting further would
separate the migration from the routes that write it, or the job from the payload the UI reads.

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. The baseline is **147 passed** (2026-08-30, after S3); confirm your number and say so if it
differs (P5 `phase-d/09` `tasks/03` may have shifted it).

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **An auto decision that cannot name its enabling admin is wrong** (ADR 0038 consequence 1). The
   job must set `resolved_by = delegation.enabled_by`, and it must read `enabled_by` from the
   `dossier_persona_delegations` row **as it was when the gate was decided** — capture it into the
   `patch_data` payload in the same step that resolves the approval, so a later `DELETE` of the
   delegation cannot orphan the record.
2. **Auto must never render as an individual sign-off** (ADR 0038 consequence 2). The `Dossier.tsx`
   render keys on `approval.patch_data.auto === true`, *not* on "resolver is an admin" — an admin who
   personally considers a gate is a substitute (S3's existing render), not auto. Do not collapse the
   two.
3. **Fail-closed, not fail-open.** If the `LLMClient` call raises, the job exits non-zero and the
   approval stays `pending`. It must not fall through to `approve` or `reject`. P2/P5's fail-open
   spool is telemetry; a decision is not.
4. **The job resolves through `approve_approval` / `reject_approval`, not `db.resolve_approval`
   directly.** `_approve_dossier_gate` flips `sections_json` and calls `_maybe_open_closing_gate`; a
   direct `db.resolve_approval` skips both and leaves the dossier half-advanced.
5. **A `claims_json` sentinel is out (VD2).** `set_pending_approvals_assignee`, `_maybe_open_closing_gate`,
   `_require_assigned_or_substitute` and `_dossier_claims` all read a bare `user_id` from `claims_json`
   — do not write `"auto:…"` there. The delegation lives only in `dossier_persona_delegations`.
6. **Enabling auto does not itself resolve anything** for a gate that has not opened yet. It resolves
   *pending* covered gates for that persona now (enqueue one job each), and covered gates that open
   later are picked up at creation time (task 02 trigger 2). A dossier with no open gates + auto
   enabled is a valid, quiet state.
7. **Disabling auto (`DELETE`) does not un-resolve a past auto decision.** It removes the standing
   delegation only. Decisions already made keep their `patch_data.auto` payload and stand (ADR 0053
   §5–6).
8. **No precondition on enable (VD6).** Do not add "slot must be unassigned" or "gate must be N days
   stale". The admin self-certifies, same posture as S3's substitute (ADR 0039).
9. **Sections 11/12 are out of scope (VD3).** If `persona` is `tech_lead` or `domain_expert`, the
   enable route returns `422` ("auto is not available for this persona in this unit") — an explicit
   refusal, not a silent no-op.
10. **Only `admin` enables auto.** `_require_org_admin` on both new routes — `403` for a non-admin
    member, `404` for an org the caller is not in. A non-admin `GET`-ing the dossier still sees the
    `auto_delegations` field (read is member-open, like the members list — phase-b/10 VD3).
11. **The synthetic identity the job uses to call `approve_approval` must be the enabling admin's**
    `user_id` and `org_id` — not a service principal — so every existing `_require_org_membership` /
    `_require_assigned_or_substitute` check inside that path passes for a real accountable human.
12. **`_maybe_open_closing_gate` creates a second `feature_scope` approval** with
    `assigned_to = claims["business_stakeholder"]`. If `business_stakeholder` is on auto, that closing
    gate must also be auto-resolved — task 02 trigger 2 fires on *any* covered gate creation,
    including this one.

---

## Problem

ADR 0038's tier 3 — admin-enabled auto — has never been built. S1 shipped the admin role; S3 shipped
tier 1b (admin substitute) and `_require_assigned_or_substitute`. What is missing: a way for an admin
to turn a persona to auto for one feature, a mechanism that produces a model recommendation and
resolves the gate from it, and a record + render that keeps the enabling admin accountable and never
looks like an individual sign-off (ADR 0038 §2, both consequences binding).

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `_require_org_admin(conn, identity, org_id)` | `agent_monitoring/api.py` ~L771 | Gating the two new `auto-delegations` routes |
| `_require_assigned_or_substitute` | `agent_monitoring/api.py` ~L557 | Unchanged — the job's synthetic admin identity passes it via the admin branch |
| `approve_approval` / `reject_approval` | `agent_monitoring/api.py` ~L669 / ~L695 | The job resolves through these, not `db.resolve_approval` (Review Note 4) |
| `_approve_dossier_gate` → `_maybe_open_closing_gate` | `agent_monitoring/api.py` ~L606 / ~L577 | Section-flip + closing-gate logic the job must not bypass |
| `approvals.patch_data` (Text, JSON) | `0001_baseline` | Where the recommendation payload is stored — no schema change to `approvals` |
| `db.create_job` + the `open-dossier` / `write-session-digest` job pattern | `agent_monitoring/api.py`, `agent_core/cli.py` ~L2704 | The `auto-persona-decision` job is enqueued and shaped the same way |
| `LLMClient` protocol + `cli_config.py::load_config` | `agent_core/models/client.py`, `agent_core/cli_config.py` | The recommendation call — provider is config (ADR 0005) |
| `agent_core/agents/change_impact.py` / `pr_review.py` recommendation prose | `agent_core/agents/` | Prior art for asking a model for a verdict + rationale over dossier context |
| `db.get_dossier` / `update_dossier_sections` / section context in `sections_json` | `agent_monitoring/db*.py` | The gate context the job feeds the model |
| `Dossier.tsx` `SectionRow` assignee `<select>` + "(substitute)" render (S3) | `agent_monitoring/frontend/src/pages/Dossier.tsx` | Extended with the auto state and the auto-resolution render |
| `useIdentity()` → `Me.role` | `agent_monitoring/frontend/src/identity.tsx`, `types.ts` | Gating the auto toggle on `role === "admin"` |

---

## API Contract

**`POST /api/dossiers/{dossier_id}/auto-delegations`** — new, admin-only, CSRF-protected.

| Field | Type | Notes |
|---|---|---|
| `persona` | string | One of `business_stakeholder`, `product_manager`, `qa_test_owner`. `422` for `tech_lead` / `domain_expert` (Review Note 9) or any other value. |
| `model_ref` | string \| null | Optional pin of the model config; `null` ⇒ the org's configured default at decision time. |

Responses: `200 {"dossier_id", "persona", "enabled_by": <caller uid>, "enabled_at"}` · `403` non-admin ·
`404` dossier absent / org not the caller's · `422` bad or out-of-scope persona. Re-enabling an
already-auto persona is `200` (overwrites `enabled_by` / `enabled_at`).

**`DELETE /api/dossiers/{dossier_id}/auto-delegations/{persona}`** — new, admin-only, CSRF-protected.
`200 {"dossier_id", "persona", "disabled": true}` · `404` if no delegation exists · `403` non-admin.
Does not touch any already-resolved approval (Review Note 7).

**`GET /api/dossiers/{dossier_id}`** — response gains `auto_delegations`:
`{ "<persona>": { "enabled_by": "<uid>", "enabled_at": "<iso>", "model_ref": <string|null> } }`.
Member-open, same as `claims`.

No contract change to `POST /api/approvals/{id}/approve|reject` — but a covered gate on an
auto-delegated persona may now be resolved by the `auto-persona-decision` job (as the enabling admin)
before any human acts.

---

## Data Changes

**One migration — `0020_dossier_persona_delegations`** (rebase onto head `0019_session_dossier_binding`).

```
dossier_persona_delegations
  dossier_id   TEXT NOT NULL           -- FK-shaped, matches dossiers.id
  persona      TEXT NOT NULL           -- business_stakeholder | product_manager | qa_test_owner
  enabled_by   TEXT NOT NULL           -- org_members.user_id of the admin
  enabled_at   TEXT NOT NULL           -- ISO8601
  model_ref    TEXT                    -- nullable
  PRIMARY KEY (dossier_id, persona)
```

Both backends (`db_sqlite.py`, `db_postgres.py`), one Alembic revision. No change to `approvals`,
`dossiers`, or `claims_json`.

`approvals.patch_data` payload for an auto-resolved gate:
`{"auto": true, "enabled_by": "<uid>", "model": "<model id used>", "verdict": "approve"|"reject", "rationale": "<text>", "recommended_at": "<iso>"}`.

---

## Implementation Plan

| # | Step | Task |
|---|---|---|
| 1 | `0020_dossier_persona_delegations` Alembic revision (both backends); `create_all`-parity in `db_sqlite.py` schema bootstrap | 01 |
| 2 | `db.set_persona_delegation(conn, dossier_id, persona, enabled_by, enabled_at, model_ref)`, `db.delete_persona_delegation(conn, dossier_id, persona)`, `db.list_persona_delegations(conn, dossier_id)` — paired across `db_sqlite.py` / `db_postgres.py`, re-exported from `db.py` | 01 |
| 3 | `POST /api/dossiers/{id}/auto-delegations` (`require_csrf_header`, `_require_org_admin`): validate `persona` ∈ the three covered, upsert the row, return `enabled_by`/`enabled_at` | 01 |
| 4 | `DELETE /api/dossiers/{id}/auto-delegations/{persona}` (same guards): delete the row, `404` if absent | 01 |
| 5 | `api_get_dossier`: add `auto_delegations` from `db.list_persona_delegations` | 01 |
| 6 | `AutoDelegationRequest` model; `map/05-surface-map.md`, `map/04-data-contracts.md` (new table, new fields) | 01 |
| 7 | Tests (K7 — user approved the core case only): admin enables → row + response; non-admin → `403`; `tech_lead` → `422`; `GET` reflects it; `DELETE` removes it and leaves a resolved approval untouched | 01 |
| 8 | `agent-cli auto-persona-decision --dossier-id --persona --org-id --approval-id` subcommand + `cmd_auto_persona_decision` | 02 |
| 9 | The job: load gate context from `sections_json`; `LLMClient` call for `{verdict, rationale}`; write `patch_data` payload; call `approve_approval` / `reject_approval` with a synthetic `Identity(user_id=enabled_by, org_id=org_id)`; `resolved_by = enabled_by` | 02 |
| 10 | Fail-closed: wrap the model call; on any exception, log, record a failed job, exit non-zero, leave the approval `pending` | 02 |
| 11 | Trigger 1 — in `POST …/auto-delegations`: after upsert, for each `pending` approval of that persona on the dossier's `primary_run_id`, `db.create_job(action="auto-persona-decision", …)` | 02 |
| 12 | Trigger 2 — in `_open_dossier_scope_and_spec_gates`, the `test_coverage` create in `cmd_*build*`, and `_maybe_open_closing_gate`: after `create_approval`, if a delegation exists for that persona, enqueue the job | 02 |
| 13 | `map/03-runtime-flows.md` — the auto-resolution flow; `docs/architecture/blocks/` if an agent block is added | 02 |
| 14 | `api.ts`: `setAutoDelegation(dossierId, persona, modelRef?)` / `clearAutoDelegation(dossierId, persona)`; `types.ts` `Dossier.auto_delegations`, `Approval.patch_data` auto shape | 03 |
| 15 | `Dossier.tsx` `SectionRow`: admin-only "Auto" toggle per covered persona; when auto is on show "Auto (enabled by ‹admin name›)" in place of the assignee `<select>` | 03 |
| 16 | `Dossier.tsx`: a gate whose `approval.patch_data.auto === true` renders "Decided by auto — delegated by ‹admin› · ‹model›" with the rationale expandable; distinct from the S3 "(substitute)" line and from a normal "resolved by" line | 03 |
| 17 | Docs: [personas.md](../../../../product/personas.md), [approval-model.md](../../../../product/approval-model.md), [hitl-decision-model.md](../../../../product/hitl-decision-model.md) — auto tier, its attribution, its render | 03 |
| 18 | Close-out per task: `docs/status/phase-b-implementation-log.md`; `docs/status/stakeholder-sync.md`; flip this Status line when `tasks/03` is done; `specs/README.md` regenerates on Stop, `unit-catalog.md` S6 prose updated by hand | each / final |

---

## Decisions Required Before Implementation

**All decisions are answered** (2026-08-30 decision session — [ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md),
[direction-wedge.md](../../../../status/direction-wedge.md)). Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Scope — build all three tiers, or tier 3 only?~~ | **RESOLVED** — tier 3 (auto) only; consultant tier + third-party delegation deferred with a record (VD1; ADR 0053 §1) |
| 2 | ~~Where does the auto delegation live — `claims_json` sentinel or a new table?~~ | **RESOLVED** — new `dossier_persona_delegations` table, migration `0020` (VD2; ADR 0053 §2) |
| 3 | ~~Which gates does auto cover?~~ | **RESOLVED** — the three approvals-backed gates only; sections 11/12 deferred (VD3; ADR 0053 §3) |
| 4 | ~~How is the auto decision produced — sync in the route or a job? What resolves the row?~~ | **RESOLVED** — a background job via `LLMClient`, resolving through `approve_approval`/`reject_approval`; fail-closed (VD4; ADR 0053 §4) |
| 5 | ~~Attribution — `resolved_via` column or inference?~~ | **RESOLVED** — `resolved_by` = enabling admin; auto-ness on the `patch_data` payload; no column (VD5; ADR 0053 §5) |
| 6 | ~~Is enabling auto gated on a precondition (uncovered slot / staleness)?~~ | **RESOLVED** — no precondition; admin enables/disables freely; a human can always override (VD6; ADR 0053 §6) |
| 7 | ~~Test scope (K7)?~~ | **RESOLVED** — core case only: delegation round-trips, the sign-off names the enabling admin, a non-admin cannot enable auto (VD7) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **S6 builds tier 3 (admin-enabled auto) only.** The paid-consultant tier (ADR 0038 tier 2) is not built or stubbed — it is "an operational commitment, not just a feature" with no pricing, staffing, qualification, or context-surface answer, and none is a coding decision. ADR 0037 / ADR 0050 §4 third-party delegation likewise stays deferred (tier 1b covers "assigned person absent"; it needs a `delegated_to` concept the schema lacks). Both are recorded deferrals, not drops. Practical fallback order: assigned human → admin substitute (1b) → admin-enabled auto. | User | 2026-08-30 |
| VD2 | **Auto is a standing delegation stored in a new table `dossier_persona_delegations`** — one row per `(dossier_id, persona)` carrying `enabled_by`, `enabled_at`, `model_ref`. **Not** a `claims_json` sentinel: every reader of `claims_json` expects a bare `user_id`, a sentinel would write a phantom assignee onto pending approvals via `set_pending_approvals_assignee`, and `{persona: string}` cannot hold `enabled_at` / `model_ref`. One migration (`0020_dossier_persona_delegations`), both backends — the first Track-S schema change since S1, and unavoidable. | User | 2026-08-30 |
| VD3 | **Auto covers `feature_scope` (Business Stakeholder), `feature_spec` (Product Manager), `test_coverage` (QA/Test Owner)** — the gates backed by an `approvals` row, which carries the recommendation payload and `resolved_by`. **Sections 11 (Tech Lead) and 12 (Domain Expert)** ratify as a plain `sections_json` flip with no approvals row and no place for the accountability payload; auto for them is deferred with a record. The enable route returns `422` for those personas — an explicit refusal. | User | 2026-08-30 |
| VD4 | **A background job `agent-cli auto-persona-decision` produces the recommendation and resolves the gate.** It loads the gate's section context, asks the configured `LLMClient` (provider is config — ADR 0005) for a `{verdict, rationale}`, writes it to the approval's `patch_data`, and resolves through **`approve_approval` / `reject_approval` with a synthetic identity for the enabling admin** — so section-flipping and `_maybe_open_closing_gate` behave identically. Model calls do not run in the API request path. **Fail-closed:** a model error leaves the gate `pending` — it never approves or rejects on error (contrast P2/P5's fail-open telemetry spool). | User | 2026-08-30 |
| VD5 | **`resolved_by` = the enabling admin's `user_id`.** Auto-ness is recorded on the approval's `patch_data` (`{"auto": true, "enabled_by": …, "model": …, "verdict": …, "rationale": …}`), captured in the same step that resolves the approval so a later `DELETE` of the delegation cannot orphan the record. **No `approvals.resolved_via` column** — S3 VD5 said add one only if a later unit must *query* substitutions in SQL; S6 only *displays* the distinction and the payload carries it. The `Dossier.tsx` render keys on `patch_data.auto === true`, never on "resolver is an admin" (which is S3's substitute case). | User | 2026-08-30 |
| VD6 | **No precondition on enabling auto.** The slot need not be uncovered and no staleness clock must elapse — the admin judges that AI can carry this decision on this feature (ADR 0038). The admin turns auto on and off freely, per persona per feature. An assigned human or admin substitute can still act on an unresolved gate, and any decision (auto included) can be re-opened through the normal staleness path — auto locks no one out. Consistent with [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) and S1/S3's non-enforcement posture. | User | 2026-08-30 |
| VD7 | **Test scope (K7): core case only** — an admin enables auto and the delegation round-trips through `GET`; an auto-resolved gate's `patch_data` names the enabling admin and `resolved_by` is that admin; a non-admin `POST …/auto-delegations` is `403`; `tech_lead` is `422`. Not an exhaustive matrix. Confirmed by the user, as with S3. | User | 2026-08-30 |
| VD8 | **The spec is a new `phase-b/17` directory.** phase-b/10 (S1) and phase-b/15 (S3) are not reopened. R2 took `phase-b/16`. Existing specs are never renumbered. | User | 2026-08-30 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | One migration (unavoidable — durable named state), two routes, one CLI job, one SPA state. Reuses `_require_org_admin`, `approve_approval`/`reject_approval`, the job pattern, `LLMClient`, `patch_data`. No `resolved_via` column, no `claims_json` change, no consultant scaffolding. |
| **Storage seam** | No direct SQL in `api.py` or the CLI job — all writes go through `db.set_persona_delegation` / `db.delete_persona_delegation` / `db.list_persona_delegations`, paired across both backends. |
| **Model seam ([ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md))** | The recommendation call goes through `LLMClient` loaded by `cli_config.py::load_config`. No hard-coded vendor; the job runs with whatever provider the org configured. |
| **[ADR 0038](../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)** | Builds tier 3 exactly as specified: the recommendation comes first, is recorded and reviewable; the decision is attributed to the admin and the delegation, not the model; auto is opt-in, per persona, per feature, never a default. Both binding consequences enforced (VD5, task 03 Review Note 2). |
| **[ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)** | Surfaced, not enforced — no precondition on enable, nothing auto-resolves outside the admin's explicit standing delegation, fail-closed on model error. |
| **HITL model** | The ratifying human is the admin, in advance — a named, recorded, revocable decision. No timeout-consent, no AI-as-persona. |
| **Verification** | Done-conditions are TestClient status codes, `dossier_persona_delegations` row assertions, `patch_data` payload assertions, a stubbed-`LLMClient` job run resolving a gate, and `pytest` + frontend build — external signal only. |

---

## Success Criteria

- [ ] `uv run pytest` baseline recorded before the first edit, reported again after each task
- [ ] `0020_dossier_persona_delegations` applies cleanly on both backends from head `0019`; `alembic upgrade head` then `alembic downgrade -1` round-trips
- [ ] `POST /api/dossiers/{id}/auto-delegations` by an admin for `product_manager` creates a row and returns `enabled_by` = the caller, `enabled_at` set; the same call by a non-admin → `403`; for `tech_lead` → `422`; for an org the caller is not in → `404`
- [ ] `GET /api/dossiers/{id}` returns `auto_delegations` with that persona; `DELETE …/auto-delegations/product_manager` removes it and returns `200`; a second `DELETE` → `404`
- [ ] With `product_manager` on auto and a pending `feature_spec` gate, running `agent-cli auto-persona-decision` (stubbed `LLMClient` returning `approve`) resolves that approval: `status = approved`, `resolved_by` = the enabling admin, `patch_data.auto === true`, `patch_data.enabled_by` = the admin, `patch_data.rationale` non-empty, and `sections_json["03"] == "ratified"`
- [ ] The same run with the stub raising → the approval stays `pending`, the job row is `failed`, exit code non-zero
- [ ] Enabling auto while a covered gate is already pending enqueues one `auto-persona-decision` job for it; a covered gate opening while a delegation exists enqueues one at creation
- [ ] `DELETE …/auto-delegations/{persona}` after an auto decision leaves that resolved approval and its `patch_data` unchanged
- [ ] `Dossier.tsx`: an admin sees an "Auto" toggle per covered persona; with auto on, the row shows "Auto (enabled by ‹admin›)"; a gate resolved under auto renders "Decided by auto — delegated by ‹admin›" with the model rationale, visibly distinct from the "(substitute)" line and a normal sign-off
- [ ] `map/05-surface-map.md`, `map/04-data-contracts.md`, `map/03-runtime-flows.md` reflect the new table, routes, response field, and job; `personas.md` / `approval-model.md` describe the auto tier and its attribution
- [ ] `uv run pytest` at or above baseline; frontend typecheck/build passes
