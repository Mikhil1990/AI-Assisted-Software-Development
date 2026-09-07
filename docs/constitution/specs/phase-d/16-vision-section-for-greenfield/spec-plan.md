# Spec Plan: Vision section for a greenfield product

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D5 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d5--vision-section-for-a-greenfield-product--agent-context)
**Depends on:** [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md) / unit D1 (`baseline_sections`, `section_ratification` — built, reused unchanged)
**Inherits (unmodified):** [phase-d/12](../12-staleness-propagation/spec-plan.md) / unit D3 (`recompute_section_staleness` — no new trigger, the existing content-hash-vs-`ratified_against_version` check already fires)
**Governing ADR:** [ADR 0076](../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md) — read it in full before this spec.
**Status:** `built` · 2026-09-01 · unit D5 · stream `agent-context` · [ADR 0076](../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md). Decisions closed 2026-09-01; two task files, both **built and verified 2026-09-01** — see the phase-d implementation log. *(Line reordered 2026-09-07: the rollup's Status grammar reads the unit tag only in the `state · date · unit · prose` order — the previous "decisions closed … · unit D5" order left the tag inside the prose group and D5's row silently dropped out of `unit-catalog.md`'s generated table.)*

---

## Start here

- **What this delivers, in one sentence:** a way for an org with no existing product to hand-write an
  arc42 section as intent, stored as an ordinary `baseline_sections` row (`produced_by` prefixed
  `authored:<email>`), ratified through the same `section_ratification` gate every derived section
  uses, and left to go stale the normal way the moment real derivation later produces different text.
- **Read before writing anything:** [ADR 0076](../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md)
  in full, [ADR 0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
  (why this must never become a target architecture), [ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
  (why this exists at all), [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  (the storage/ratification shape this spec reuses verbatim), [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (`observed`/`ratified`), `spec-ontology.md` § *Section ownership* (which persona ratifies which
  section — unchanged by this spec), this spec's **Review Notes**, and the last two entries of
  [direction-wedge.md](../../../../status/direction-wedge.md).
- **This is a small unit by design.** ADR 0076's central finding is that `baseline_sections` already
  has everything a vision section needs (`produced_by` is free text, `status='ratified'` is already
  gated to one writer). **No migration.** The work is: one backend authorization/stamping rule, and a
  frontend authoring surface that did not exist before (there is no baseline-sections viewing/editing
  page in the SPA today — `Dossier.tsx` renders dossier gates, not section bodies).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **≥334 passed**
  (2026-09-01 §8 baseline) — say so if yours differs.
- **Task split:** `tasks/01` — backend: server-side `produced_by` stamping for cookie-authenticated
  writes to `POST /api/baseline/sections`, and the onboarding-guidance doc update (connect an
  empty/scaffold repo first). `tasks/02` — frontend: the authoring/viewing surface, wired to the
  existing generic ratification UI (`Approvals.tsx` already renders `section_ratification` gates —
  nothing new needed there).
- **Out of scope (named so a task does not drift into it):** any change to `cmd_open_dossier`,
  `ProductUnderstandingAgent`, or `BaselineDeriver` (ADR 0076 Decision 3/4 — the transition to a
  derived section is the existing, unmodified re-derivation path); any change to `recompute_section_staleness`
  or the staleness UI (D3, unmodified); a "vision-only" org type or a nullable `repo_connection_id`
  (ADR 0076 rejected this); gating re-derivation to protect a freshly-signed vision section from churn
  (ADR 0076 rejected this — later unit if evidence demands it); feeding a vision section into anything
  beyond storage and dossier amendment (no new consumer is built here).

---

## Problem

An org with no existing product cannot use this platform's core loop at all today. `RepoOnboarder.run`
and `BaselineDeriver` both require code to read — Product Understanding derives sections 01/03/12 from
the codebase graph, Change Impact/Incident Learning derive 11 from a diff and incident history, Feature
Build derives 10 from a test run. A repository with nothing in it produces a `baseline_sections` table
with **zero rows**, and [phase-d/06](../06-onboarding-and-first-run/spec-plan.md)'s Feature Dossier has
nothing to amend. [ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
named the fix — a hand-authored vision section — but specified none of its mechanics. That is this
spec.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | `POST /api/baseline/sections` stamps `produced_by = f"authored:{identity.email}"` **server-side** for cookie-authenticated calls, ignoring any client-supplied `produced_by`; PAT-authenticated calls are unchanged | ⬜ | `tasks/01` — ADR 0076 §1 |
| 2 | Cookie-authenticated calls to that endpoint never accept `input_digest` or `correspondence` (no deterministic input document exists for hand-typed text) | ⬜ | `tasks/01` |
| 3 | Any of the 12 arc42 section numbers may be authored — no drafting-agent coverage restriction applied to authored writes | ⬜ | `tasks/01` — ADR 0076 §1, contrast with ADR 0047 §4's derived-coverage limit |
| 4 | Onboarding docs state the prerequisite plainly: a greenfield org connects an empty/scaffold repo (ordinary onboarding) before authoring a vision section | ⬜ | `tasks/01` — `docs/status/deployment.md` |
| 5 | A frontend surface to list a repo connection's `baseline_sections` rows (all 12 possible, present-or-absent), and to author/edit the text of any section, showing `status`, `version`, `produced_by` | ⬜ | `tasks/02` |
| 6 | The authoring surface calls `POST /api/baseline/sections` with no `input_digest`/`correspondence`, and refreshes the row from the response (`version`, `content_hash` may or may not have moved — a byte-identical resubmit is a real no-op per ADR 0047 §2, and the UI must not claim a save happened when the row shows no version change) | ⬜ | `tasks/02` |
| 7 | Ratifying an authored section uses the existing `Approvals.tsx` `section_ratification` rendering unmodified — no new ratification UI | ⬜ | `tasks/02` — verify only, do not rebuild |

## Existing System Fit

Names the exact things to reuse. A duplicate mechanism is the failure mode.

- **`agent_monitoring/api.py::api_ingest_baseline_section`** (`POST /api/baseline/sections`, ~line
  2423) — the only endpoint this spec touches on the backend. Requirement 1/2 add an
  `identity.auth_source == "cookie"` branch that overrides `body.produced_by` and clears
  `body.input_digest`/`body.correspondence` before calling `db.upsert_baseline_section`; everything
  else in that function (repo-connection existence check, correspondence-source validation) is
  unchanged and still runs for PAT calls.
- **`agent_monitoring/db_sqlite.py::upsert_baseline_section` / `db_postgres.py` mirror** — unchanged.
  Its content-hash no-op collapse, its `status != 'observed'` guard, and its `produced_by` write are
  exactly what an authored write goes through.
- **`agent_monitoring/api.py::_approve_section_ratification`** (the `POST
  /api/baseline/sections/{id}/ratification` handler) and `db.ratify_baseline_section` — unchanged, the
  only writer of `status='ratified'`. Requirement 7 verifies this already works for an authored row; it
  does not add a second ratification path.
- **`GET /api/orgs/{org_id}/repos/{repo_id}/baseline`** (list) and
  **`GET /api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}`** (one row) — already built read
  routes; the frontend surface (Requirement 5) reads through these, no new GET route.
- **`agent_monitoring/frontend/src/pages/Approvals.tsx`** — `isSectionRatification` already renders a
  `section_ratification` gate generically. Requirement 7 is a verification step, not new code.
- **`agent_monitoring/frontend/src/pages/Dossier.tsx`** — renders the five dossier gate sections but
  **not** section bodies; it is not extended by this spec. The new surface is a separate page/route.
- **`spec-ontology.md` § Section ownership** — the accountable-persona table the authoring surface
  should surface (who ratifies section N), read-only reference, not re-derived.

## Functional Behavior (proposed)

```
Greenfield org (no code yet):
  → connects an empty/scaffold repository through ordinary onboarding (X1 path)
      → repo_connection_id now exists; baseline_sections has zero rows for it
  → admin (or whichever persona owns the section) opens the vision-section surface
  → picks an arc42 section number, writes prose, saves
      → POST /api/baseline/sections { repo_connection_id, arc42_section, text }
      → backend stamps produced_by="authored:<email>", strips input_digest/correspondence
      → upsert_baseline_section: no existing row → INSERT version=1, status='observed'
  → accountable persona ratifies via the existing approvals inbox
      → status='ratified', ratified_against_version=1

Later, the product now has real code:
  → a dossier is opened against the same repo (cmd_open_dossier, unmodified)
      → ProductUnderstandingAgent derives 01/03/12 for real, writes through the same
        upsert_baseline_section path
      → if the derived text's content hash differs from the authored text: version → 2,
        produced_by flips to "product_understanding" (or whichever agent), status stays
        whatever it was ('ratified' is not silently cleared — ADR 0039)
      → D3's recompute_section_staleness sees version (2) > ratified_against_version (1)
        on the existing approval row → marks it stale, unmodified mechanism
  → the persona who signed the vision section sees it stale in their queue, same as any
    other staled ratification, and re-ratifies against reality or does not
```

## API Contract (proposed)

No new routes. `POST /api/baseline/sections` gains the auth-source branch described in Requirement 1/2;
its request/response shape is unchanged.

## Data Changes

**None.** No migration. `baseline_sections.produced_by` (already `TEXT`, nullable) is the only field
this spec's data model touches, and it is a value convention (`authored:<email>` prefix), not a schema
change.

## Contracts (proposed)

- **`produced_by` gains a reserved prefix**: any value beginning `authored:` means a human wrote the
  text through the cookie-authenticated path. No other writer may use that prefix. A future reader that
  needs to distinguish authored from derived parses this prefix — it is not given its own column
  (ADR 0076 Decision 1).
- **`repo_connection_id` on `baseline_sections` stays non-nullable.** A vision section is always scoped
  to a real (possibly empty) repo connection. This spec does not touch the constraint.
- **The `UniqueConstraint("repo_connection_id", "arc42_section")` is load-bearing here.** It is exactly
  what forces the greenfield→derived transition to be a version bump on the same row rather than a
  second row — do not work around it.

## Risks & Open Questions

| Risk | Handling |
|---|---|
| A human-authored row could be mistaken for agent-derived content in a UI that does not check `produced_by` | Requirement 5 shows `produced_by` on the authoring surface; Review Notes flag any screen that renders `baseline_sections` text without distinguishing origin |
| A client could forge `produced_by` to fake agent provenance | Requirement 1 — the backend stamps it for cookie auth regardless of what the client sent; a PAT call is a trusted runtime context and is unchanged |
| An admin re-derivation churns and stales a just-signed vision section on a near-empty scaffold repo | Accepted behavior per ADR 0076 (rejected the gating alternative). Not solved here; if it proves a real nuisance in practice, it is a later, separately-decided unit |
| The frontend surface duplicates/conflicts with the dossier's section rendering | Existing System Fit above is explicit: `Dossier.tsx` is not extended; this is a new, separate surface reading the same rows |

## Implementation Plan

1. Backend stamping/validation rule on `POST /api/baseline/sections` for cookie-authenticated calls,
   plus the onboarding-doc prerequisite note — `tasks/01`.
2. Frontend authoring/viewing surface, verified against the existing generic ratification UI —
   `tasks/02`.

## Decisions Required Before Implementation

**None.** All decisions are closed by [ADR 0076](../../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md).
A task that reads like a fork (e.g. "either reuse `baseline_sections` or build a separate table") is a
defect in the task file — see *Verified Decisions*.

## Verified Decisions

| # | Decision | Where |
|---|---|---|
| VD1 | A vision section is a `baseline_sections` row; no new table, no new column | ADR 0076 §1 |
| VD2 | `produced_by = "authored:<email>"`, stamped server-side from the identity, never client-trusted | ADR 0076 §1 |
| VD3 | Any of the 12 arc42 sections may be authored; no drafting-agent coverage restriction | ADR 0076 §1 |
| VD4 | A `repo_connection_id` must exist first — no vision-only org type, no nullable FK | ADR 0076 §1 |
| VD5 | Ratification is the existing `section_ratification` gate; authoring never itself ratifies | ADR 0076 §2 |
| VD6 | The transition to a derived section is an ordinary version bump through the unmodified re-derivation path; no new trigger | ADR 0076 §3 |
| VD7 | `cmd_open_dossier` and the dossier mechanism are unmodified; no separate code path for a vision-covered section | ADR 0076 §4 |

## Constitutional Alignment

- `A5` / `A7` — extends `api_ingest_baseline_section` and reuses `upsert_baseline_section` in both DB
  backends unchanged; no new service, no new store function.
- `N9` — no new mechanism introduced where an existing one (D1's storage/ratification, D3's staleness)
  already covers the case.
- `K3` — no new route; the auth-source branch on the existing route is documented in `map/05`.
- `K7` — tests only where the Success Criteria name them.

## Success Criteria

- A cookie-authenticated `POST /api/baseline/sections` call with a forged `produced_by` value in the
  body is stored with `produced_by == "authored:<the calling user's email>"`, not the forged value.
- The same call with `input_digest`/`correspondence` present in the body ignores both — no
  `section_correspondence_edges` rows are written, and a second identical call is **not** short-circuited
  by a stale digest (there is none to check).
- A PAT-authenticated call to the same endpoint is byte-for-byte unaffected — its own `produced_by`
  value is stored as sent, matching current (pre-this-spec) behavior exactly.
- An authored section for any arc42 number 01–12 can be created, including ones with no built drafting
  agent (e.g. 02, 04) — `upsert_baseline_section` applies no coverage check.
- An authored, unratified section, then re-derived by `cmd_open_dossier` against a repo that now has
  real content differing from the authored text: `version` increments, `produced_by` no longer starts
  `authored:`, and — if it had been ratified — the existing `stale` flag on its approval row is set by
  the unmodified `recompute_section_staleness`, verified by re-running D3's existing test path against
  this scenario's inputs, not a new mechanism.
- The frontend surface lists all `baseline_sections` rows for a repo connection (present sections shown
  with status/version/produced_by, absent sections shown as authorable-but-empty), lets an authorized
  user save text for any section, and a save that reproduces byte-identical text visibly does not bump
  the shown version.
- `Approvals.tsx` renders and resolves a `section_ratification` gate opened against an authored section
  with no code change to that component.
- `uv run pytest` passes at or above the recorded baseline.

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A migration in this diff is a defect.** ADR 0076's whole point is that D1's schema already
   suffices. If a task adds a column or a table, it has drifted from the decision.
2. **Trusting a client-supplied `produced_by` for a cookie-authenticated write defeats VD2.** The
   stamping must happen server-side, unconditionally, for every cookie-auth call to this endpoint — not
   only when the field is absent from the body.
3. **Do not build a second ratification UI or a second approvals-resolve path.** If `Approvals.tsx`
   needs a code change to show an authored section correctly, that is worth flagging as a surprise
   (Existing System Fit said it is already generic) — investigate why before assuming a new component
   is needed.
4. **Do not touch `cmd_open_dossier`, `BaselineDeriver`, or `recompute_section_staleness`.** VD6/VD7
   are explicit that the transition and the dossier path are unmodified. A diff touching any of them
   has built the rejected "gate re-derivation" alternative, not this spec.
5. **The vision section must not become a scored target.** Nothing built here may compare a later
   derived section's text against the authored text and report a "match"/"drift" score — that is
   exactly the authored-ideal-as-reference ADR 0034 forbids. The only comparison that exists is the
   plain content-hash-differs check D1/D3 already do for the version bump.
6. **A missing `repo_connection_id` should fail exactly like it already does today** (404, per the
   existing check in `api_ingest_baseline_section`) — no new error path for "no repo connected yet."
