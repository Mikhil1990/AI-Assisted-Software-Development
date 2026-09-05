# Spec Plan: The product brain — product-scoped baseline, block/seam roster, and the level-1 gate

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D8 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d8--the-product-brain--agent-context--mode-a-structure-already-decided)
**Depends on:** [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md) / D1 (`baseline_sections`, `section_ratification`, `BaselineDeriver` — re-scoped, not rebuilt) · [phase-d/13](../13-product-ontology-and-onboarding-interview/spec-plan.md) / D6 (`product_profiles`, the authored ontology — extended to v2) · [phase-d/12](../12-staleness-propagation/spec-plan.md) / D3 (`recompute_section_staleness` — **inherited unmodified**)
**Supersedes in part:** [phase-d/11](../11-correspondence-edges/spec-plan.md) / D2 — `section_correspondence_edges` is retired into `block_realizations` ([ADR 0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md))
**Governing ADRs:** [0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) (product scope, §05, who signs) · [0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) (blocks, seams, the cut) · [0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) (decide twice, the benchmark) · [0095](../../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) (ontology v2). **Read all four before writing anything.**
**Status:** `built` · 2026-09-06 · unit D8 · stream `agent-context` · all nine task files across five sessions (B1–B5), pytest 555 passed. [ADRs 0092–0095](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md); structure settled 2026-09-05 in [the-product-brain.md](../../../../vision/the-product-brain.md) § *The structure*, now a built record. See [docs/status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) for the session-by-session real signals.

---

## Start here

- **What this delivers, in one sentence:** one arc42 picture per **product** instead of one per repo
  connection, with an unsigned block/seam/realization roster hanging off §05, a level-1 decision gate
  on the front of the dossier flow that dispatches a feature to the repos that must execute it, and a
  callback counter that measures whether that dispatch was any good.
- **Read before writing anything:** [ADR 0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
  [0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md),
  [0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  and [0095](../../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)
  **in full**; [the-product-brain.md](../../../../vision/the-product-brain.md) § *The structure*
  (the closed input the ADRs were written from); this spec's **Review Notes**; the task file for the
  step you are on; and the last two entries of [status/agent-context.md](../../../../status/agent-context.md).
- **This is a five-session unit. Nine task files, grouped into five sessions** (2026-09-05 —
  [CLAUDE.md §2](../../../../../CLAUDE.md) permits a spec to group its task files, and this spec does):

  | Session | Task files | Migration |
  |---|---|---|
  | **B1** | `01` + `02` | `0040` |
  | **B2** | `03` + `04` | `0041` |
  | **B3** | `05` + `06` | `0042` |
  | **B4** | `07` alone | none |
  | **B5** | `08` + `09` | none |

  **The group is the session unit — do not take more than the group.** Two conditions bind every one
  of them: **at most one migration per session** (which is why `01`/`03`/`06` are each in a different
  group), and **each task file's Evaluation Criteria are verified in full before the next task in the
  group starts** — not batched to the end. `07` is alone because it is the largest non-migration task
  in the unit. If a group plainly exceeds what you can implement *and verify* in one sitting, say so
  at the start and split it at the task boundary — never mid-task.

  **Nothing is dropped by grouping.** Every task file's Steps and **every** Evaluation Criterion are
  executed exactly as written — the group changes *when* sessions end, never *what* is verified. And a
  grouped session writes **one** dated implementation-log entry naming **both** task files, their
  Steps, and both sets of criteria with their real signals ([ADR 0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)
  — one diary entry per session, not per task).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **≥558 passed**
  (2026-09-05 `CLAUDE.md` §8 baseline) — say so before starting if yours differs.
- **The structure is not a menu.** Everything in the-product-brain.md § *The structure* is closed:
  the signed grain, the six objects, the five typed links and the one cut, seam placement, how repos
  arrive, who signs, the two human touchpoints, the benchmark and the change order. A task that reads
  like a fork on any of them is a defect in the task file.
- **Out of scope (named so a task does not drift into it):** a repo-to-repo mesh; merging code indexes
  across repos; inventing the how-to by merging each repo's rules file (all three are named
  anti-goals in [the-product-brain.md](../../../../vision/the-product-brain.md) § *The gap*); a
  `products` table separate from `product_profiles`; org-level Architect slots; any UX persona; a
  computed breaking-change verdict; re-adding authored section↔section correspondence; anything in
  unit **D9**'s repo-profile document.

### Task map — the seven-step change order, in dependency order

| Task | Change-order step | Migration |
|---|---|---|
| [`01`](tasks/01-product-scope-lift.md) — lift `baseline_sections` to product scope | 1 | `0040` |
| [`02`](tasks/02-ontology-v2-repo-roles.md) — ontology v2: repo roles + per-repo build/test | *(ADR 0095 — prerequisite for the import)* | none |
| [`03`](tasks/03-roster-tables.md) — the four roster tables; retire `section_correspondence_edges` | 2 | `0041` |
| [`04`](tasks/04-first-import.md) — the ordered first import that populates the roster | 2 (populator) | none |
| [`05`](tasks/05-section-05-derivable.md) — §05 derivable + the persona vocabulary | 3 | none |
| [`06`](tasks/06-dossier-product-scope-and-touches.md) — re-scope dossiers, add `dossier_touches` | 4 | `0042` |
| [`07`](tasks/07-level-1-gate-and-handoff.md) — the level-1 gate and the version-stamped hand-off | 5 | none |
| [`08`](tasks/08-seam-change-approval.md) — the `seam_change` approval type | 6 | none |
| [`09`](tasks/09-callback-counter.md) — the callback counter and the drift check | 7 | none |

---

## Problem

Every knowledge object this platform stores is scoped to **one repo connection**: `baseline_sections`
(`UNIQUE(repo_connection_id, arc42_section)`), `section_correspondence_edges` (repo-relative paths),
`dossiers`, `repo_connections.product_rules_override`. A product with four repositories therefore has
four unrelated stories, and:

1. **There is no product-level object.** A second repo starts a second story instead of joining the
   first — even though [ADR 0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
   already gives the org exactly one `product_profiles` row and
   [spec-ontology.md](../../../../vision/spec-ontology.md) has always said the baseline is one per
   product.
2. **Nothing says which repo realizes which piece.** An agent in the API repo cannot learn that its
   change reaches the web app.
3. **Seam detail is not recorded** — we can say two pieces connect; we cannot say what the contract
   is, who owns it, or who consumes it, so we cannot tell a repo what it must not break.
4. **Mid-execution discoveries have nowhere to land.** When a repo finds the plan was wrong, no path
   updates the truth and re-notifies the other repos.
5. **§05 Building Block View — the section the roster needs — is not derived at all.**
   `BASELINE_SECTIONS` is `("01", "03", "12", "11", "10")`.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | `baseline_sections` re-keyed `UNIQUE(product_id, arc42_section)`, `product_id = product_profiles.id` resolved via the built `get_or_create_org_product_profile` | ⬜ | `tasks/01` — ADR 0092 §1 |
| 2 | Migration backfills every existing row to its org's profile; a collision with **two ratified rows fails the migration**, one-or-fewer keeps the ratified/highest-version row and names what it dropped | ⬜ | `tasks/01` — ADR 0092 §6 |
| 3 | Ontology **v2**: a `record_list` type, a required `repositories` field (`url`/`role`/`build_command`/`test_command`), v1 product-level build/test demoted to optional monorepo shorthand | ⬜ | `tasks/02` — ADR 0095 |
| 4 | `product_blocks`, `product_seams`, `seam_consumers`, `block_realizations` — product-scoped, unsigned, no `status`, no `version`, no `ratified_*` | ⬜ | `tasks/03` — ADR 0093 §1/§2/§4 |
| 5 | `section_correspondence_edges` dropped, with its store functions, its API surface and the `correspondence` argument on the baseline ingest path | ⬜ | `tasks/03` — ADR 0093, migration 0024's own "disposable projection" note |
| 6 | An ordered multi-repo first import derived from `repositories[].role` (backends → database → frontend → other), **presented as a suggestion the human may reorder**, with the order used recorded | ⬜ | `tasks/04` — ADR 0095 §2 |
| 7 | Import conflicts **stop** and present generated options for a human to pick; the existing block list is rendered beside any proposal; no auto-matching | ⬜ | `tasks/04` — ADR 0093 rejected alternatives |
| 8 | `"05"` in `BASELINE_SECTIONS` with `prompts/baseline/05/`, its input document assembled **from the block and seam rows**, through the unmodified ADR 0048 input gate | ⬜ | `tasks/05` — ADR 0092 §4 |
| 9 | `architect` added to `DOSSIER_PERSONAS`; **no** new dossier gate; **not** added to `ALLOWED_ORG_PERSONAS`; **no** UX persona; `SECTION_ACCOUNTABLE_PERSONA` map validates the ratification-open route | ⬜ | `tasks/05` — ADR 0092 §5 |
| 10 | `dossiers` re-scoped to `product_id`; `dossier_touches` rows (`dossier → block｜seam｜section`, stamped `predicted`｜`actual`) | ⬜ | `tasks/06` — ADR 0094 §2 |
| 11 | A `level_1_decision` gate on the front of the dossier flow — **a human sits in every one**, no self-answering, no new session kind | ⬜ | `tasks/07` — ADR 0094 §2 |
| 12 | A **stored** per-repo hand-off document (`dossier_handoffs`, created in migration `0042`), stamped with the §05 version it was cut from and never regenerated on read | ⬜ | `tasks/06` (table) + `tasks/07` (writer) — ADR 0094 §3 |
| 13 | A `seam_change` approval type with a human-ticked "does this break existing callers?"; ticked ⇒ every consuming connection notified before it lands | ⬜ | `tasks/08` — ADR 0094 §4 |
| 14 | Callback counter: per feature, plus a separate tally of callbacks caused by an **unknown** consumer; `predicted` vs `actual` compared at close; a close-time drift question to whoever signed | ⬜ | `tasks/09` — ADR 0094 §5/§6 |
| 15 | An unrecorded consumer list renders **"unknown consumers — human check"** everywhere, never "no consumers" | ⬜ | `tasks/03`, `04`, `07`, `09` — ADR 0093 §5 |

## Existing System Fit

Names the exact things to reuse. **A duplicate mechanism is the failure mode of this unit** — almost
everything it needs is already built at the wrong scope.

- **`agent_monitoring/db_sqlite.py::upsert_baseline_section` + the Postgres mirror** — the
  content-hash no-op collapse, the `status != 'observed'` guard and the `input_digest` gate are
  correct and stay. Only the lookup key changes.
- **`agent_monitoring/db_sqlite.py::create_section_ratification_approval` /
  `agent_monitoring/api/_helpers.py::_approve_section_ratification`** — the **only** writer of
  `status='ratified'`, with its stale-on-arrival version refusal. Unchanged; §05 rides it.
- **`agent_monitoring/staleness.py::recompute_section_staleness`** — **unmodified.** It compares
  `baseline_sections.version` to `approvals.ratified_against_version`; roster staleness is free
  because moving a block moves §05's version. Any task that adds a second staleness path has drifted.
- **`agent_monitoring/db.py::get_or_create_org_product_profile`** (both backends, ADR 0077) — the
  `product_id` resolver. Do not write a second one, and do not add a `repo_connections` →
  `product_profiles` FK.
- **`agent_core/baseline_deriver.py`** — `BASELINE_SECTIONS`, `PRODUCED_BY`,
  `assemble_input_document`, `compute_input_digest`, `load_section_prompt` and the
  `<!-- prompt_version: N -->` marker. §05 is a sixth entry in existing machinery, **not** a seventh
  agent and **not** a capability card (ADR 0048 §3).
- **`agent_core/ontology/loader.py`** — `_ALLOWED_TYPES`, `_parse`'s fail-loud validation,
  `_artifact_path`'s `v{N}` resolution, `compute_completeness`'s pure static-required-field model, and
  `UNKNOWN_ANSWER`. v2 extends all of them; none is replaced.
- **`agent_monitoring/api/_helpers.py::DOSSIER_PERSONAS` / `DOSSIER_GATE_SECTION` /
  `_maybe_open_closing_gate`** — `DOSSIER_PERSONAS` gains one string. **The other two are not
  touched**; a sixth gate breaks ADR 0094 §7.
- **`POST /api/dossiers/{id}/assignments`** (`api_assign_dossier_persona`, admin-only, ADR 0050) —
  the assignment path for `architect`. No new assignment route.
- **The `approvals` table and `POST /api/approvals/{id}/approve`** — `seam_change` is a new `type`
  value in an established pattern (`section_ratification`, `cloud_change`, `pr_review`), with its
  payload in `patch_data`. **No new approvals table, no migration for the type itself.**
- **`agent_monitoring/api/_app.py::api_open_section_ratification`** — where the
  `SECTION_ACCOUNTABLE_PERSONA` validation lands. Note it validates `body.persona` against nothing
  today; that is the hole task 05 closes, not a feature.
- **`agent_monitoring/migrations/versions/0024_section_correspondence_edges.py`** — read its docstring
  before dropping the table; it already declares itself a disposable projection.
- **`agent_core/agents/onboarding.py::RepoOnboarder.run`** — the existing per-repo onboarding path the
  ordered import orchestrates. The import sequences it; it does not replace it.

## Functional Behavior (proposed)

```
Existing PoC, four repos, going to MVP:
  admin runs the onboarding interview (D6, ontology v2)
    → answers `repositories`: [{api, backend, …}, {worker, backend, …},
                               {db, database, …}, {web, frontend, …}]
    → derived import order: api, worker  →  db  →  web   (shown as a SUGGESTION;
      the admin may reorder; the order actually used is recorded)
  for each repo, in that order: RepoOnboarder.run (unchanged)
    → derives 01/03/12 at PRODUCT scope now (first repo creates the row,
      later repos re-derive the same row — version bumps iff text changed)
    → proposes blocks / seams / realizations for this repo
    → a conflict with what is already there STOPS the import:
      the existing block list is rendered beside the proposal, options are
      generated, the human picks.  No auto-matching, ever.
  §05 is derived FROM the resulting rows (ADR 0048 input gate) → `observed`
    → nobody is asked to sign it.  No Architect need exist.

A feature arrives:
  LEVEL 1 (gate on the front of the dossier flow) — a human ALWAYS sits here
    → joins product_blocks / product_seams / seam_consumers / block_realizations
    → "touches blocks {b}, seams {s}; repos {r} execute; {p} signs"
    → any seam whose consumer list is `unknown` degrades the answer to
      "unknown consumers — human check"  (never "no consumers")
    → writes dossier_touches rows, stamped `predicted`
    → cuts a per-repo hand-off DOCUMENT, stored, stamped with §05's version
  LEVEL 2 — each repo decides its slice against its OWN code index.
           The brain never sees another repo's file paths.
  LEVEL 3 — build.  If the plan was wrong:
    → a `seam_change` approval, assigned to the seam's owner,
      with a human-ticked "does this break existing callers?"
    → ticked ⇒ every consuming connection is notified BEFORE it lands
    → on approval the truth is updated and affected repos are re-notified
    → the callback is COUNTED (and separately, if it was caused by an
      unknown consumer)

At close:
  → dossier_touches `actual` is written
  → actual ≠ predicted ⇒ a question to WHOEVER SIGNED:
      "we expected X, the code did Y — fine, or is something wrong?"
    The code wins the text either way.  Only a human-classified
    "something wrong" scores against the metric.
```

## API Contract (proposed)

Read/write surfaces for the roster and the new gate. Exact paths are the task files'; the shapes are
fixed here.

| Route | Purpose | Task |
|---|---|---|
| `GET /api/products/{product_id}/baseline` (+ `/{arc42_section}`) | product-scoped replacements for the repo-scoped baseline reads | `01` |
| `POST /api/baseline/sections` | unchanged shape minus `correspondence`; resolves `product_id` server-side | `01`, `03` |
| `GET｜POST /api/products/{product_id}/blocks` · `/seams` · `/seams/{key}/consumers` · `/realizations` | the roster | `03` |
| `POST /api/products/{product_id}/import` | the ordered import; returns the suggested order and any conflict options | `04` |
| `POST /api/dossiers/{id}/level-1` | the level-1 gate; writes `predicted` touches, returns the per-repo hand-offs | `07` |
| `GET /api/dossiers/{id}/handoffs/{connection_id}` | the stored, §05-version-stamped hand-off | `07` |
| `POST /api/seams/{seam_key}/changes` | opens a `seam_change` approval | `08` |
| `GET /api/products/{product_id}/benchmark` | derived callback + drift numbers, never stored | `09` |

## Data Changes

Three migrations, in this order. **Everything else in this unit is additive at the code level only.**

| Rev | Change | Notes |
|---|---|---|
| `0040` | `baseline_sections`: add `product_id`, backfill, re-key `UNIQUE(product_id, arc42_section)`, drop `repo_connection_id` | ADR 0092 §1/§6. Fails loud on a two-ratified collision |
| `0041` | create `product_blocks`, `product_seams`, `seam_consumers`, `block_realizations`; **drop** `section_correspondence_edges` | ADR 0093. All four product-scoped and unsigned |
| `0042` | `dossiers`: add `product_id`, backfill, drop `repo_connection_id`; create `dossier_touches` **and `dossier_handoffs`** | ADR 0094 §2/§3 |

`0039_founder_links` is the current head. `approvals` is **not** migrated — `seam_change` is a `type`
value, `patch_data` carries its payload.

## Contracts (proposed)

- **`product_id` is `product_profiles.id`**, resolved only through `get_or_create_org_product_profile`.
  No second resolver, no `products` table, no `repo_connections → product_profiles` FK.
- **A roster row is never signed.** `product_blocks`, `product_seams`, `seam_consumers` and
  `block_realizations` carry no `status`, no `version`, no `ratified_by`, no `ratified_against_version`,
  and no approval gate is ever opened against one. Each belongs to exactly one arc42 section and
  inherits that section's owner and staleness.
- **A seam has exactly one `provider_block_key`.** Two providers is not representable, by design.
- **The platform never stores a contract schema** — `identifier`, `owner_persona`, `stability`,
  `relationship` and the consumer list, and nothing else.
- **`seam_consumers.evidence` ∈ `derived｜declared｜unknown`**, and `unknown` degrades every dependent
  answer to *"unknown consumers — human check"*. **"No consumers" is a reserved statement that may
  only be made about a seam whose consumer list is `derived` or `declared` and empty.**
- **`dossier_touches.kind` ∈ `predicted｜actual`.** `predicted` is written at level 1, `actual` at
  close; neither overwrites the other.
- **The benchmark is derived and never stored.** No score column, no LLM in the path (ADR 0006).
- **The per-repo hand-off is a `dossier_handoffs` row, written once and never overwritten**, carrying
  the §05 `version` it was cut from in its own column; that version must stay resolvable after the
  section moves on.

## Risks & Open Questions

| Risk | Handling |
|---|---|
| **The unknown-consumer list — the headline risk.** A seam with a missing consumer produces a *confidently wrong* fan-out, and level 2 cannot catch it because the consumer sits in a repo nobody is looking at | `seam_consumers.evidence`; the mandatory "unknown consumers — human check" degradation (Requirement 15); a separate benchmark tally for callbacks caused by an unknown consumer (ADR 0094 §5) |
| **Block grain drift** — repo one joins with 4 coarse blocks, repo two proposes 30 fine ones | A **bounded noise cost, not the headline risk**: level 1 is over-inclusive by design and level 2 re-decides locally. Lever: the import renders the existing block list beside the proposal (Requirement 7). **No cap** — ADR 0039 |
| A block that **spans two repos**, coarsely defined | The one case level 2 cannot fix. Mitigated only by the written grain rule of thumb (*one deployable thing, or one datastore, or one external system*) and by human review at import. Accepted, named |
| The lift's migration discards a human signature | Requirement 2 — two ratified rows **fail** the migration. ADR 0039: nothing may quietly clear a decision |
| §05 churns and stales its signer on every re-index | The ADR 0048 input gate is unchanged: identical block/seam rows produce no LLM call and no version bump |
| The level-1 human stop gets routed around because it fires on every feature | Accepted and recorded as the design's throughput limit (ADR 0094 §7). If real usage shows it being bypassed, that is evidence for a new ADR, not a silent relaxation |
| Losing `section_correspondence_edges` loses D2's section↔code join | It is **replaced**, not deleted: `block_realizations` carries the same edge at product scope with a block in the middle. Migration 0024 already called the table a disposable projection |
| A page-to-page staleness link a customer expected (01 → 04 → 05) | **Permanently cut**, deliberately, with the cost stated in ADR 0093 §3. Pages flag each other only when they share a block |

**No open questions.** All decisions are closed by ADRs 0092–0095.

## Implementation Plan

1. Product-scope lift of `baseline_sections` (migration `0040`) — `tasks/01`.
2. Ontology v2: `record_list`, `repositories`, demoted v1 fields — `tasks/02`.
3. The four roster tables; retire `section_correspondence_edges` (migration `0041`) — `tasks/03`.
4. The ordered, conflict-stopping first import that populates the roster — `tasks/04`.
5. §05 derivable, plus the persona vocabulary and the ratification-route validation — `tasks/05`.
6. Dossiers re-scoped to product; `dossier_touches` (migration `0042`) — `tasks/06`.
7. The level-1 gate and the version-stamped per-repo hand-off — `tasks/07`.
8. The `seam_change` approval type and consumer notification — `tasks/08`.
9. The callback counter and the close-time drift check — `tasks/09`.

## Decisions Required Before Implementation

**None.** All decisions are closed by [ADR 0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
[0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md),
[0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
and [0095](../../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md),
on top of the structure settled 2026-09-05. A task file that phrases any of the Verified Decisions
below as a fork is a defect in the task file.

## Verified Decisions

| # | Decision | Where |
|---|---|---|
| VD1 | The arc42 section, at product scope, is the **only** signed, versioned, staleable grain | ADR 0092 §1/§3 |
| VD2 | `product_id` is `product_profiles.id` via `get_or_create_org_product_profile`; no new product entity | ADR 0092 §1 |
| VD3 | ADR 0047 §1/§2/§4/§5 survive verbatim; only §3's connection scoping is superseded | ADR 0092 §2 |
| VD4 | Blocks and seams are unsigned rows, each belonging to exactly one section, inheriting its owner and staleness | ADR 0092 §3 |
| VD5 | §05's prose is **generated from** the roster rows through the unmodified ADR 0048 input gate | ADR 0092 §4 |
| VD6 | `architect` is an assignable dossier persona; no new gate, no org slot, no UX persona | ADR 0092 §5 |
| VD7 | The migration backfills; two ratified rows colliding **fails** it | ADR 0092 §6 |
| VD8 | A seam is a **node** with exactly one provider and N consumers; the platform never stores the schema | ADR 0093 §1 |
| VD9 | Block grain is a written rule of thumb, never validated, capped or warned on | ADR 0093 §2 |
| VD10 | Authored section↔section correspondence is **cut**; pages flag each other only via a shared block | ADR 0093 §3 |
| VD11 | Five typed links; `block_realizations` replaces `section_correspondence_edges` and generalizes Realization across repos | ADR 0093 §4 |
| VD12 | `unknown` consumers degrade to *"unknown — human check"*, never *"no consumers"* | ADR 0093 §5 |
| VD13 | Seams are described in §05 when internal, rendered into §03 when crossing; never §08 | ADR 0093 §6 |
| VD14 | A feature is decided twice; the brain orchestrates level 2 and never performs it | ADR 0094 §1 |
| VD15 | Level 1 is a gate on the existing dossier flow, not a new session kind, and a human sits in every one | ADR 0094 §2 |
| VD16 | The per-repo hand-off is a stored document stamped with the §05 version it was cut from | ADR 0094 §3 |
| VD17 | A callback is a `seam_change` approval with a human-ticked breaking question; breakage is never computed | ADR 0094 §4 |
| VD18 | The benchmark is callbacks **and** `predicted` vs `actual`, per feature, with an unknown-consumer sub-tally; it is a measurement, never a gate | ADR 0094 §5 |
| VD19 | The code wins the text; the person who signed is always asked, and only their "something wrong" scores | ADR 0094 §6 |
| VD20 | Exactly two mandatory human touchpoints per feature; a third in the normal path needs a superseding ADR | ADR 0094 §7 |
| VD21 | Ontology v2 adds a `record_list` type and a required `repositories` field; four role values | ADR 0095 §1/§2 |
| VD22 | The v1 product-level build/test fields stay as optional monorepo shorthand; per-repo is authoritative; no answer-store migration | ADR 0095 §3 |
| VD23 | Import order is derived from roles and offered as a **suggestion** the human may reorder; conflicts stop the import and generate options | ADR 0095 §2, ADR 0093 rejected alternatives |

## Constitutional Alignment

- **`A5` / `A7` — extend before create.** The lift re-keys a built table rather than adding a second
  one; §05 is a sixth entry in `BASELINE_SECTIONS`; `seam_change` is a new `type` on the built
  `approvals` table; `architect` is one string in a built tuple. The only genuinely new objects are the
  four roster tables, `dossier_touches` and `dossier_handoffs`, none of which has an existing home at
  any scope.
- **`K1` — a seam requires an ADR.** Four were written before this spec: the product-scope lift, the
  block/seam model, the decide-twice flow and the ontology amendment.
- **`K7`** — tests only where a task file's Evaluation Criteria name them.
- **`N9`** — no duplicate mechanism: D3's staleness, D1's ratification, D6's ontology loader and the
  approvals queue are all reused unmodified in shape.
- **`N14`** — the core constitution is untouched; every product-shaped rule lands in an ADR.
- **99-execution-enforcement's anti-bloat limits** — this spec is the explicit approval for three
  migrations, six new tables and two new approval types (`level_1_decision`, `seam_change`). Nothing
  beyond that list may be added without a new decision.

## Success Criteria

- `agent_monitoring/migrations/versions/` contains exactly **three** new revisions (`0040`, `0041`,
  `0042`) at the end of this unit, chained from `0039_founder_links`, creating exactly **six** new
  tables (`product_blocks`, `product_seams`, `seam_consumers`, `block_realizations`,
  `dossier_touches`, `dossier_handoffs`) and dropping exactly one (`section_correspondence_edges`).
- `grep -rn "repo_connection_id" agent_monitoring/` returns **no** hit inside `baseline_sections` or
  `dossiers` store functions; `grep -rn "section_correspondence_edges" --include=*.py .` returns no
  hit outside `docs/` and the dropping migration.
- Two repo connections in one org, both onboarded, produce **one** set of `baseline_sections` rows —
  `SELECT COUNT(*) FROM baseline_sections WHERE product_id = ? AND arc42_section = '01'` returns `1`.
- A migration run against a fixture where one org has two connections with the same section, **both
  `ratified`**, exits **non-zero** and names the org, the section and both row ids. The same fixture
  with one ratified row migrates cleanly and keeps the ratified row.
- `agent_core.baseline_deriver.BASELINE_SECTIONS == ("01", "03", "12", "11", "10", "05")` (order
  immaterial), `agent_core/prompts/baseline/05/system.md` carries a `<!-- prompt_version: -->` marker,
  and deriving §05 twice from **identical** block/seam rows makes **zero** LLM calls the second time
  and leaves `version` unchanged.
- Adding one `product_blocks` row and re-deriving §05 bumps `baseline_sections.version` for `"05"`,
  and the **unmodified** `recompute_section_staleness` flags a ratification signed against the
  previous version — verified by re-running D3's existing test path, not a new mechanism.
- `"architect" in DOSSIER_PERSONAS` and `"architect" not in ALLOWED_ORG_PERSONAS`;
  `DOSSIER_GATE_SECTION` and `_maybe_open_closing_gate` are byte-identical to their pre-unit form
  (`git diff` shows no change); no persona containing `ux` exists anywhere in
  `agent_monitoring/api/_helpers.py`.
- `POST /api/baseline/sections/{id}/ratification` with `persona="nonsense"` returns `422`; with
  `persona="architect"` on section `"05"` returns `201`; with `persona="architect"` on section `"07"`
  returns `422` (the accountable persona there is `sre_ops`).
- An ontology **v2** profile with a `repositories` answer of two items where one item's
  `test_command` is missing reports that item as incomplete via `compute_completeness`; a **v1**-pinned
  profile's completeness result is byte-identical to today's.
- A level-1 pass over a product with a seam whose `seam_consumers.evidence == "unknown"` returns text
  containing `unknown` and **never** the string `no consumers`.
- A `seam_change` approval with the breaking box ticked produces one notification per consuming
  connection **before** the approval resolves; untick produces none.
- The benchmark endpoint returns callbacks-per-feature, the unknown-consumer sub-tally, and a
  predicted-vs-actual comparison, all computed at request time — `grep` finds no stored score column
  in any migration in this unit.
- `uv run pytest` passes at or above the recorded baseline after every task.

## Review Notes

Regressions that pass a naive reading of the Success Criteria. **Read these before reviewing, not at
review time.**

1. **A second staleness path is the most likely regression.** Roster staleness is supposed to be
   *free*: a block moves → §05's input document moves → the hash moves → the version bumps → D3's
   existing check fires. A diff that adds staleness logic for blocks, seams, or realizations has
   rebuilt what ADR 0092 §3 says it gets for nothing.
2. **A `status` or `version` column on a roster table defeats VD4** even if nothing reads it. Blocks
   and seams are never individually signed; a column that makes it *possible* is the beginning of the
   queue-that-only-fills.
3. **"No consumers" appearing anywhere for an `unknown` list is the headline defect.** Check every
   render path — API JSON, level-1 output, the hand-off document, the SPA — not just the one the test
   covers. Empty-list-means-none is the natural code and the wrong answer.
4. **Do not auto-match a joining repo's proposed blocks against existing ones**, however obvious the
   match looks. The import renders both lists and a human picks. A similarity heuristic here is a
   silent, unrecoverable merge.
5. **A sixth mandatory dossier gate breaks ADR 0094 §7 on day one.** `architect` is an *assignable
   slot*. If a diff touches `DOSSIER_GATE_SECTION`, `_maybe_open_closing_gate`, or the five gate
   types, it has misread VD6.
6. **A computed "this is breaking" verdict on a seam change violates VD17**, even as a hint or a
   default for the tick box. We do not hold the schema. A suggested default is a computed verdict with
   a softer name.
7. **The benchmark must not gate anything.** A threshold, a warning banner, a blocked dossier, or a
   "score too low" branch anywhere is ADR 0039's rejected governor.
8. **Do not let level 1 self-answer**, including via a "confidence" shortcut or an auto-approve for
   simple features. ADR 0094 §2 overruled exactly that, deliberately.
9. **The brain must never read another repo's file paths.** If level 1's implementation reaches into a
   repo's code index, it has become level 2 and lost the property that makes it cheap and auditable.
10. **Re-adding a section↔section link — even as a nullable column "for later" — needs a superseding
    ADR.** VD10 is a permanent subtraction with a stated cost, not an omission.
11. **A migration that silently resolves a two-ratified collision defeats VD7.** Failing the upgrade
    is the intended behaviour; "be helpful and pick one" discards a human signature.
12. **Ontology v1 must keep loading.** `product_ontology.v1.json` stays on disk and v1-pinned profiles
    must behave identically. A diff that deletes it or forces existing profiles to v2 has broken every
    org onboarded before this unit.
13. **The hand-off is a stored document, not a message.** If it is generated on read, the §05 version
    stamp means nothing and the callback count it underwrites is unfalsifiable.
