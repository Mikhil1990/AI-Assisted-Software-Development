# Spec Plan: Staleness Propagation — a ratification goes stale when its section moves

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D3 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d3--staleness-propagation). **Last link of the D1 + D2 → D3 chain — the headline of the whole document layer.**
**Depends on:** [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md) (unit D1 — `baseline_sections`, per-section `version`, the `section_ratification` gate, `ratified_against_version`) **and** [phase-d/11](../11-correspondence-edges/spec-plan.md) (unit D2 — `section_correspondence_edges`, the two read queries). **D2 must be built first.**
**Governing ADRs:** none new. [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, not enforced — no cap, no expiry, no escalation, no auto-resolution; **nothing quietly clears a decision**),
[ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(a signature records the version it was signed against; resolved items are the persona's record and are what goes stale),
[ADR 0047 §Consequences](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(D3 inherits a concrete trigger: `version` past `ratified_against_version`), [product-vision.md §6.1](../../../../vision/product-vision.md).
**Status:** `built` · 2026-08-30 · unit D3 · tests `272` · Mode A + Mode B (`tasks/01`, Steps 1–8) both closed. Migration `0025`; the signed section text is snapshotted onto the ratification record, a deterministic `recompute_section_staleness` flags stale ratifications on a real version bump and opens a fresh gate per persona, `GET /api/approvals/{id}/delta` renders the prose diff + current artifacts, minimal SPA markers. Nothing enforces (ADR 0039). Postgres unverified in-room. **The D1 + D2 → D3 chain is now closed.**

---

## Start here

- **What this delivers, in one sentence:** when an agent re-derivation bumps a ratified baseline
  section's `version`, every ratification signed against an earlier version is **flagged stale**
  (never silently cleared), a **fresh `section_ratification` gate** is opened for the original signer
  with a **delta** (a prose diff against the version they signed, plus the section's current
  correspondence artifacts), and it sits there until a human re-ratifies — nothing expires,
  escalates, or self-clears.
- **Read before writing anything:** [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
  in full (this is the spec's spine), [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (`observed`/`ratified`, the queue is a record), [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md)
  Verified Decisions + `_approve_section_ratification` (the built ratify path this extends),
  [phase-d/11](../11-correspondence-edges/spec-plan.md) VD6 (edges are **not** versioned — the delta
  degrades accordingly), this spec's **Review Notes**, the last two entries of
  [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit — the number D2's implementation
  log records at its close-out. `uv run alembic heads` → this spec's migration takes the next free
  revision after D2's.
- **Task split:** one file — [`tasks/01`](tasks/01-snapshot-propagation-delta-and-surface.md).
  `approvals` columns migration → snapshot the ratified text at ratify time → the deterministic
  `recompute_section_staleness` in the ingest handler → fresh-gate opener → the delta read →
  `?stale=` on the approvals list → minimal SPA marker → docs/map.
- **Out of scope (named so a task does not drift):** any cap on blocking edges, any expiry / timeout
  / silence-becomes-consent, any escalation ladder, any auto-re-ratification, any code path that
  *closes/hides/downgrades* a pending or stale decision without a human act (all of this is
  [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
  rejected — a change here needs an ADR that supersedes it); a full staleness queue screen (that
  overlaps unit S2's per-person queue — this ships a marker, not a screen); edge-set diffing (D2 VD6
  — no edge history exists); staleness for `dossiers.sections_json` (that is not the baseline object);
  the greenfield vision section (D5).

---

## Problem

[product-vision.md §6.1](../../../../vision/product-vision.md) names staleness propagation as **the
core capability**: when an upstream document changes, every downstream decision ratified against the
old version becomes stale — still signed, but against something that no longer holds — and naming
those, with the delta, and routing them back to the accountable persona is what the product is *for*.
"Deploy pipelines and change-advisory boards record that a sign-off happened; none of them can answer
*what it was signed against, and whether that still holds*."

Everything needed is now built or specified: D1 gave sections a per-section `version` and a
ratification that records `ratified_against_version`; D2 gives the section→code edge. But D1
deliberately does **nothing** when a `version` moves past a `ratified_against_version` — it "leaves
`ratified_against_version=1` sitting next to `version=2` and does nothing with it" (phase-d/10
Functional Behavior). This unit is what acts on that gap — and only that. [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
already settled that the platform **surfaces** state and the organization acts on it: there is no
enforcement branch to design, which is exactly why this was blocked and is now buildable.

## Planned Scope

| # | Requirement | Notes |
|---|---|---|
| 1 | `approvals` gains `section_text_snapshot`, `section_snapshot_version`, `stale`, `stale_against_version` (all nullable / default 0) — one additive migration | the ratification *record* carries what was signed |
| 2 | On resolving a `section_ratification` gate (approve), snapshot the section's current `text` + `version` onto the approval row | so "the version you signed" has a body, not just a number |
| 3 | `recompute_section_staleness(conn, org_id, repo_connection_id, arc42_section, current_version)` — **deterministic**, in `agent_monitoring`; called from the ingest handler **only when `upsert_baseline_section` bumped the version** | ADR 0035 amendment: display/derivation logic here must not be an agent |
| 4 | For each resolved `section_ratification` with `section_snapshot_version < current_version` and `stale = 0`: set `stale = 1`, `stale_against_version = current_version` | the resolved row is the record — it is flagged, **not reopened** (ADR 0039) |
| 5 | …and open **one** fresh `section_ratification` gate against `current_version`, `persona` + `assigned_to` copied from the staled ratification, `supersedes` = the staled approval id | idempotent — no duplicate fresh gate for the same section/persona/version |
| 6 | `GET /api/approvals/{id}/delta` — for a stale resolved row or a superseding gate: `{signed_version, current_version, prose_diff, current_artifacts}` | prose_diff = unified diff of snapshot vs current `baseline_sections.text`; artifacts from D2's `get_section_artifacts` |
| 7 | `GET /api/approvals?assigned_to=me&stale=true` surfaces the stale resolved rows; the fresh gates already surface as pending | reuses S2's `assigned_to` |
| 8 | Minimal SPA: a `⚠ stale — ratified against v2, now v4` badge per section in `Settings.tsx::BaselinePanel`; a stale marker + delta link in `Approvals.tsx` | display-only |
| 9 | `map/04`, `map/05`, dated `docs/status/` + implementation-log entries | close the loop |

## Existing System Fit

- **`agent_monitoring/api.py::_approve_section_ratification`** (~783) — the *only* path that writes
  `status='ratified'`. It already loads the `section` row and enforces the version-match refuse. Add
  the snapshot write here, and (separately, in the ingest handler) the recompute call. It also
  already has the "gate opened against v2, section now v4 → refuse" guard — **keep that**; D3 does not
  loosen it, it adds the *fresh gate* that the refused resolver should have been handed.
- **`agent_monitoring/api.py::api_ingest_baseline_section`** (~1935) — after `db.upsert_baseline_section`,
  D2 already teaches this handler to detect "did the row change". Reuse that same signal to gate the
  `recompute_section_staleness` call. Version bumped → recompute; no-op or first insert → nothing.
- **`db.upsert_baseline_section`** — returns the row (and, post-D2, a changed flag). The recompute
  needs `row["version"]`; do not recompute the hash again.
- **`agent_monitoring/db_sqlite.py` / `db_postgres.py`** — `create_*_approval` helpers +
  `resolve_approval` + `list_approvals` (with the `assigned_to` filter from S2 / migration `0015`).
  The fresh gate uses the same `create` helper the original `section_ratification` opener uses
  (`POST /api/baseline/sections/{id}/ratification` → check what D1's `tasks/02` named it). Add a
  `set_ratification_snapshot(conn, approval_id, text, version)` and a
  `mark_ratification_stale(conn, approval_id, against_version)` — small, mirrored.
- **`section_correspondence_edges` + `db.get_section_artifacts`** (unit D2) — the delta's
  `current_artifacts`. If D2's table is empty for the section (thin 11/10 case), `current_artifacts`
  is `[]` — fine.
- **`agent_monitoring/frontend/src/pages/Settings.tsx::BaselinePanel`** (D1) and `Approvals.tsx`
  (S2 / S5) — the two surfaces. Badge only; no new route, no new page.
- **`difflib.unified_diff`** — stdlib, for `prose_diff`. No new dependency.

## Functional Behavior (proposed)

```
Ratify section 11 at version 3  (existing D1 flow, + new snapshot):
  _approve_section_ratification:
    refuse if section.version != gate target_version   (D1 guard — unchanged)
    db.ratify_baseline_section(section_id, ratified_against_version=3, ratified_by=…)   (D1)
    db.set_ratification_snapshot(approval_id, text=section.text, version=3)             (NEW)

Later, a re-index changes section 11's text  →  upsert bumps version 3 → 4:
  api_ingest_baseline_section:
    row, changed = db.upsert_baseline_section(…)          (D2 signal)
    if changed and row.version increased:
        recompute_section_staleness(org, repo_connection_id, "11", current_version=4):
          for appr in resolved section_ratification approvals for this section
                      where section_snapshot_version < 4 and stale = 0:
              db.mark_ratification_stale(appr.id, against_version=4)
              if no open section_ratification gate for (section, appr.persona, target=4):
                  open one: persona=appr.persona, assigned_to=appr.assigned_to,
                            supersedes=appr.id, target_version=4

Signer sees it:
  GET /api/approvals?assigned_to=me&stale=true   → the flagged resolved row (their record)
  GET /api/approvals?assigned_to=me              → the fresh pending gate (their action)
  GET /api/approvals/{fresh_gate_id}/delta       → { signed_version: 3, current_version: 4,
                                                     prose_diff: "--- v3 … +++ v4 …",
                                                     current_artifacts: [{path, source}] }
  → signer re-ratifies the fresh gate against v4  → new snapshot at v4, new record.
    The old stale row stays, as history (ADR 0035). Nothing auto-clears it.
```

## Data Changes

**`approvals`** — one additive migration, next free revision after D2's:

| Column | Type | Notes |
|---|---|---|
| `section_text_snapshot` | text NULL | the section body as signed; set only on `section_ratification` approve |
| `section_snapshot_version` | integer NULL | the `version` signed against (mirrors `ratified_against_version` on the section, kept here so the record is self-contained) |
| `stale` | integer NOT NULL default 0 | `0`/`1`; set `1` by `recompute_section_staleness`, never cleared by any automated path |
| `stale_against_version` | integer NULL | the section `version` that staled this row |

No new table. **No change** to `baseline_sections`, `section_correspondence_edges`, `dossiers`. The
`section_ratification` gate type already exists (D1, app-level constant).

## Contracts (proposed)

- **Nothing clears a stale row automatically.** `stale` goes `0 → 1` in `recompute_section_staleness`
  and nowhere else; it is never set back to `0` (a re-ratification creates a *new* approval — the old
  one stays flagged as the historical record, ADR 0035). Any code that sets `stale = 0`, deletes a
  stale row, or hides it from a query contradicts [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md).
- **The trigger is the deterministic `version` delta** — never an LLM, never an edge event, never a
  timer (ADR 0035 amendment, ADR 0039).
- **One fresh gate per (section, persona, version)** — idempotent recompute; re-indexing twice at the
  same version does not stack gates.
- **The delta is a delta** — `prose_diff`, not the full current text (product-vision §6.1: "a delta
  review, not a full re-read").
- **Best-effort recompute** — a staleness-computation exception must not fail the baseline ingest
  (the section still stores; the stale flag can be recomputed on the next ingest). Wrap it.
- **Surfaced ≠ enforced** — no endpoint blocks a release, a merge, or a dossier close because a
  section is stale. There is no such call in scope.

## Risks & Open Questions

- **Edges are not versioned (D2 VD6)** — so `current_artifacts` in the delta is *context*, not "here
  is exactly what changed". A signer gets the prose diff (precise) plus the section's current code
  footprint (approximate). Better edge-diffing needs edge history — a named later refinement, not
  this unit.
- **`assigned_to` may be null** on an older `section_ratification` row (S2 backfills from
  `claims_json` but a ratification opened before a claim, or by an admin, may lack it). Then the
  fresh gate has `assigned_to = null` and surfaces only in the unfiltered queue — acceptable, noted.
- **A section can stale several ratifications at once** (multiple personas signed section 11). The
  recompute loops; each gets its own flag + fresh gate. Test the multi-persona case.
- **Churn** — if D2's input-gate is working, `version` only moves on real change, so staleness only
  fires on real change. If a task finds staleness firing on every re-index, the bug is upstream in
  D1/D2's gate, not here — but D3's tests should catch it (criterion 4).
- **Migration ordering** — D3's migration must chain off D2's. Confirm `alembic heads` at task start.
- **Postgres** — no live PG locally; SQL mirrored, migration backend-neutral. Stub-verify.

## Implementation Plan

One task file, [`tasks/01`](tasks/01-snapshot-propagation-delta-and-surface.md):

| Step | What | Files |
|---|---|---|
| 1 | `approvals` 4-column additive migration, up/down verified both dialects (SQLite live) | `agent_monitoring/migrations/versions/00NN_*.py` |
| 2 | `set_ratification_snapshot` + `mark_ratification_stale` store fns (both backends + `db.py`); `list_approvals` gains a `stale` filter param | `db_sqlite.py`, `db_postgres.py`, `db.py` |
| 3 | `_approve_section_ratification` writes the snapshot after `ratify_baseline_section` | `agent_monitoring/api.py` |
| 4 | `recompute_section_staleness` (deterministic module fn) + the fresh-gate opener; called from `api_ingest_baseline_section` on a version bump, best-effort | `agent_monitoring/api.py` (or a small `agent_monitoring/staleness.py`) |
| 5 | `GET /api/approvals/{id}/delta` — snapshot vs current `baseline_sections.text` unified diff + `get_section_artifacts` | `agent_monitoring/api.py` |
| 6 | `GET /api/approvals?assigned_to=me&stale=true` | `agent_monitoring/api.py` |
| 7 | SPA: `BaselinePanel` stale badge (needs a per-section "is there a stale ratification" read — add to the `GET …/baseline` response, or a small count); `Approvals.tsx` stale marker + delta link | `frontend/src/{api.ts,pages/Settings.tsx,pages/Approvals.tsx}` |
| 8 | Close the loop: `map/04` (`approvals` columns), `map/05` (`/delta`, `?stale=`), `docs/status/agent-context.md` + `phase-d-implementation-log.md`; flip the Status line | docs |

## Decisions Required Before Implementation

**None — decision-complete.** Resolved 2026-08-30 (user, this session), recorded as Verified
Decisions below. No new ADR: [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
already made every product-shape call this unit rests on.

## Verified Decisions

| # | Decision | By | Date |
|---|---|---|---|
| VD1 | **Propagation = the direct trigger + D2 edges for the delta.** The stale trigger is deterministic: a ratified section's `version` moving past `ratified_against_version`. Because the input document (ADR 0048 §2) already contains codebase-map artifacts, a code change that matters re-derives the section anyway. D2's `section_correspondence_edges` are used to render "which code this section covers" in the delta and to power the reverse query — not as an independent trigger. A separate code-push trigger and a "suspect but not stale" third state were rejected. | User | 2026-08-30 |
| VD2 | **The delta shown to the signer = a prose diff + the section's current correspondence artifacts.** Prose diff of the signed snapshot vs the current section text (`difflib`), plus `get_section_artifacts`. "Version numbers + full current text" was rejected (that is the full re-read product-vision §6.1 rules out); "prose diff only" was rejected (drops the code-footprint context D2 exists to give). | User | 2026-08-30 |
| VD3 | **The ratified text is snapshotted onto the ratification record at ratify time.** `baseline_sections` overwrites `text` in place on a version bump — there is no history. Rather than a full per-version history table, the `approvals` row for a `section_ratification` gate carries `section_text_snapshot` + `section_snapshot_version`. ADR 0047 §2 already defers a whole-baseline snapshot to unit D4; a full history table can be promoted there if a release needs it. | User | 2026-08-30 |
| VD4 | **A stale ratification flags the resolved row and opens a fresh gate — it does not reopen the original.** The resolved `approvals` row is the persona's historical record (ADR 0035) and gains `stale` + `stale_against_version`. A **new** `section_ratification` gate is opened against the current version, `persona`/`assigned_to` copied, `supersedes` = the staled approval. Reopening the original to `pending` was rejected — it destroys the record and edges toward "quietly clearing" (ADR 0039). "Flag only, no fresh gate" was rejected — it gives the signer no queued action. | User | 2026-08-30 |
| VD5 | **Minimal read-only SPA marker.** A stale badge in `BaselinePanel` and a stale marker + delta link in `Approvals.tsx`. A dedicated staleness queue screen was rejected as overlapping unit S2's per-person queue and exceeding the done-condition. API + store only was rejected — "a stale flag nobody can see isn't *surfaced*" (ADR 0039). | User | 2026-08-30 |
| VD6 | **Recorded as Verified Decisions, no new ADR.** [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) already made the product-shape decision (surfaced, not enforced; compute-and-render only). This unit is its build. | User | 2026-08-30 |
| VD7 | **The recompute is deterministic platform logic, not an agent.** It lives in `agent_monitoring` (a `staleness.py` module or inline in `api.py`), computes from `approvals` rows and `baseline_sections.version` only. Routing it through an LLM would violate ADR 0006 and ADR 0035's amendment ("the display logic is deterministic and must not be an agent"). | ADR 0035 amendment | 2026-08-30 |
| VD8 | **Nothing expires, escalates, or self-clears.** No timeout, no silence-becomes-consent, no escalation ladder, no auto-re-ratification, no cap on how many ratifications one section can stale. `stale` is set once and only a human re-ratification (a new approval) supersedes it. Any deviation needs an ADR superseding [ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md). | ADR 0039 | 2026-08-30 |

## Constitutional Alignment

| Rule | How this spec complies |
|---|---|
| **Extend before create (A5/A7)** | Reuses `approvals` + the `section_ratification` gate type + S2's `assigned_to` + `list_approvals`; adds columns, not a table. The delta uses stdlib `difflib` and D2's read fn. |
| **Seam / ADR discipline (K1)** | No seam change. No new agent, no `LLMClient` touch. New routes (`/delta`, `?stale=`) → `map/05` edit (in scope). Every product-shape call is pre-carried by ADR 0039 / 0035. |
| **Hosted app never executes (ADR 0015)** | The recompute is arithmetic over stored rows — no clone, no model, no code execution. |
| **Deterministic vs LLM (ADR 0006 / ADR 0035 amendment)** | The stale trigger and the recompute are deterministic; no model in the loop. |
| **Nothing quietly clears a decision (ADR 0039 / K1)** | `stale` is monotonic `0→1`; the original row is flagged, never reopened or deleted; re-ratification is a new human act. |
| **Map updated with the wiring** | Step 8 updates `map/04` + `map/05`. |

## Success Criteria

- [ ] `uv run alembic upgrade head` adds the 4 `approvals` columns; `downgrade -1` drops them cleanly (SQLite live; Postgres dialect-neutral).
- [ ] Ratifying a `section_ratification` gate at section version N → the approval row has `section_text_snapshot` = the section text and `section_snapshot_version = N`.
- [ ] Ingesting a **text-changing** re-derivation of that section (version N→N+1) → the resolved approval now has `stale = 1`, `stale_against_version = N+1`; **and** exactly one new `section_ratification` gate exists, `status = pending`, `persona` + `assigned_to` matching the staled row, `supersedes` = the staled approval id.
- [ ] Ingesting a **no-op** re-derivation (matching `input_digest`, or identical text) → `stale` stays `0`, **no** new gate. (This is the churn check.)
- [ ] Ingesting the same version-bumping derivation **twice** → still exactly one fresh gate (idempotent recompute).
- [ ] A section with **two** persona ratifications, both older than the current version → both flagged, two fresh gates, one per persona.
- [ ] `GET /api/approvals/{fresh_gate_id}/delta` → `signed_version` = N, `current_version` = N+1, `prose_diff` is a non-empty unified diff, `current_artifacts` is a list (possibly empty for 11/10).
- [ ] `GET /api/approvals?assigned_to=me&stale=true` returns the flagged resolved row; `&stale=false` / omitted does not (unless it's also pending).
- [ ] Re-ratifying the fresh gate at N+1 → new snapshot at N+1; the **old** stale row is unchanged (still `stale=1`) — nothing auto-cleared it.
- [ ] No endpoint anywhere rejects an action "because a section is stale" (grep the diff — there is no such branch).
- [ ] `BaselinePanel` renders the stale badge; `Approvals.tsx` renders the marker + delta link; `tsc --noEmit` clean.
- [ ] `uv run pytest` → baseline + new tests, no regressions. Real number in the log.
- [ ] `map/04` (`approvals` columns), `map/05` (`/delta`, `?stale=`) updated; implementation-log + agent-context entries dated.

## Review Notes

- **The trigger is `version`, full stop.** If a task makes staleness fire from a `section_correspondence_edges`
  change, a git push, or a timer, that is VD1 / VD8 violated — reject it.
- **`stale` is monotonic.** Grep for any write of `stale = 0` outside the migration default. There
  should be none. A re-ratification does not clear the old row — it adds a new one (ADR 0035).
- **The original approval is never reopened.** If a task flips the staled row back to `pending`
  instead of opening a fresh gate, that is VD4 rejected and edges into ADR 0039's "quietly clearing".
- **No enforcement.** If any endpoint gains a "stale → 409/403" branch, that is ADR 0039 rejected —
  this unit surfaces, it does not block.
- **The delta is a diff, not a dump.** If `/delta` returns the whole current section text instead of
  a `difflib` diff, that is VD2 / product-vision §6.1 ("delta review, not a full re-read").
- **Best-effort recompute.** A `recompute_section_staleness` exception must not 500 the ingest — the
  section must still store. Wrap it; log at `error`.
- **Idempotency is not optional.** The recompute runs on every version-bumping ingest; it must not
  stack fresh gates. The "twice" criterion is the check.
- **No LLM.** `recompute_section_staleness` and `/delta` import no model client (VD7).
- **This is the last link — don't scope-creep into D4/D5.** No release sign-off object, no whole-
  baseline snapshot, no greenfield vision section.
