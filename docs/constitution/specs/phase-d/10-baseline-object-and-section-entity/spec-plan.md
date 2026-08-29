# Spec Plan: The Baseline Object & the `Section` Entity

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D1 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d1--the-baseline-object-and-the-section-entity). **First link of three chains: D1→D3, D1→D4, D1→D5.**
**Depends on:** [phase-d/06](../06-onboarding-and-first-run/spec-plan.md) (the dossier that amends this; migration `0007`, `dossiers` table)
**Extends:** [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md) (reporting-to-backend pattern via [phase-b/13](../../phase-b/13-native-skill-runs-reach-history/spec-plan.md) / [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md))
**Governing ADR:** [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) — read it before this spec.
**Status:** decisions closed 2026-08-29 (Mode A session, ADR 0047 + Verified Decisions D1–D8 below); ready to schedule. **Mode B.**
**Build progress (2026-08-29):** `tasks/01` **steps 1–5 built and verified** — the `baseline_sections`
table (Alembic `0017`, rebased onto `0016`), the normalization/hash helper, the store fns (both
backends), `POST /api/baseline/sections`, and `agent-cli report-baseline`. **Blocked before step 6:**
the spec assumes a built agent drafts arc42 prose for sections 01/03/12 — none does (Product
Understanding produces a structured context, not per-section prose). **A Mode A decision session is
required** to define how `baseline_sections.text` is produced (the deterministic arc42-derivation
contract) before step 6 / `tasks/02` can proceed. See the 2026-08-29 phase-d implementation-log
entry and [direction-wedge.md](../../../../status/direction-wedge.md).

---

## Start here

- **What this delivers, in one sentence:** a stored, versioned `baseline_sections` table — one row per
  arc42 section a *built* agent derives (01/03/12 at onboarding; 11/10 on the first dossier/PR run) —
  each `observed` on derivation, each version bumped only when its normalized text changes, and a
  ratification path (reusing `approvals`) that **rejects any attempt to mark a section `ratified`
  without a human signature and a `ratified_against_version`**.
- **Read before writing anything:** [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  in full, [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (`observed` vs `ratified`), [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  (no at-rest source; hosted app never computes), this spec's **Review Notes**, and the last two
  entries of [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **≈137 passed**
  (post phase-b/10 / unit S1, 2026-08-29). `phase-b/14` / unit S2 built revision **`0015`**
  (`approvals.assigned_to`) on 2026-08-29 — the actual current head is `0015_approvals_assigned_to`,
  and the baseline is **140 passed**. `phase-b/11` (unit P6) has an unbuilt plan now claiming
  **`0016`**; this spec takes **`0017`**, down-revision = whatever `uv run alembic heads` reports at
  task start (`0015` if P6 has not landed, `0016` if it has). Verify the head before writing.
- **Task split:** `tasks/01` — schema, the ingest path, onboarding writes 01/03/12. `tasks/02` — the
  dossier/PR run writes 11/10, the ratification gate + guard, the read API, minimal SPA surface.
- **Out of scope (named so a task does not drift into them):** correspondence edges (unit D2),
  staleness propagation / any stale-marking behaviour (unit D3), the per-stakeholder queue (unit S2),
  the greenfield vision section (unit D5), rewiring the dossier merge to write baseline rows,
  sections 02/04/05/06/07/08/09, a whole-baseline snapshot version.

---

## Problem

[ADR 0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
and [ADR 0040](../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
establish that a change to an existing product is a **Feature Dossier amending a Product Architecture
Baseline**. `phase-d/06` built the dossier. The baseline it amends **does not exist as an object**:
dossier section status is a JSON blob on `dossiers`, there is no `Section` row anyone can ratify
*against*, and therefore:

- Nothing downstream can ever be *stale* — staleness (ADR 0035) is defined relative to a signed
  version, and there is no signed, versioned section to move away from. Unit D3 is unspecifiable.
- A release sign-off (unit D4) has nothing to sign — it "signs a section at a version".
- Two dossiers touching the same area are two unrelated blobs, not a detectable collision.

This unit builds the amended object: the baseline, made of versioned `Section` rows.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | A `baseline_sections` table, both DB backends, Alembic `0017`, additive | ❌ Not built | `tasks/01` |
| 2 | Onboarding derives sections 01/03/12 → one `observed` row each, `version = 1` | ❌ Not built | Product Understanding is deterministic, repo-only; `tasks/01` |
| 3 | First dossier/PR run derives sections 11 (Change Impact + Incident Learning) and 10 (Feature Build evidence) → `observed` rows | ❌ Not built | `tasks/02`; reuses the `open-dossier` sequencing already built by phase-d/06 |
| 4 | Re-derivation bumps `version` **iff** `sha256(normalized_text)` changed; identical text is a no-op | ❌ Not built | `tasks/01` |
| 5 | Derived text reaches the backend via a PAT-authenticated ingest call, fail-open-spooled (ADR 0044 style) | ❌ Not built | `tasks/01` |
| 6 | `section_ratification` gate type on `approvals`; ratifying denormalizes `status`/`ratified_against_version`/`ratified_by`/`ratified_at` onto the row | ❌ Not built | `tasks/02` |
| 7 | A write path that sets `status = 'ratified'` without a resolved `section_ratification` approval **and** a non-null `ratified_against_version` is rejected | ❌ Not built | `tasks/02` — the invariant, encoded in code (see below) |
| 8 | `GET` read API: the baseline for a repo connection, and one section with its version + status | ❌ Not built | `tasks/02` |
| 9 | Minimal SPA surface: the baseline sections for a connected repo, each showing version + `observed`/`ratified` | ❌ Not built | `tasks/02` |

## Existing System Fit

Names the exact things to reuse. A duplicate mechanism is the failure mode.

- **`agent_monitoring/db_sqlite.py` / `db_postgres.py`** — `create_dossier` / `get_dossier` /
  `update_dossier_sections` (lines ~974–1033, sqlite) are the pattern for the new
  `*_baseline_section` store functions. `DOSSIER_SECTIONS = ("01","03","12","11","10")` (sqlite
  ~971) is the same section set — reuse the constant, do not redefine it.
- **`agent_monitoring/migrations/versions/0007_dossier_persona_gates.py`** — the template for `0017`:
  `op.create_table` + two indexes (`tenant_id`, `repo_connection_id`), `downgrade` drops both indexes
  then the table. `approvals.persona` and the gate-type list live here — add `section_ratification`
  the same way the dossier gate types were added.
- **`agent_monitoring/api.py`** — `api_onboard_repo` (~1271), `api_get_onboarding` (~1303) for the
  onboarding-state read pattern; the `POST /api/runs` ingest handler added by phase-b/13 is the
  template for the new baseline ingest endpoint (PAT auth via the same dependency).
- **`agent_core/cli.py`** — `cmd_onboard_repo` (192), `RepoOnboarder.run` with its `on_progress`
  callback (the new "derive baseline sections" step hangs off the same callback);
  `cmd_open_dossier` (262) and `_open_dossier_scope_and_spec_gates` (406) for where 11/10 derivation
  and the ratification gate hook in; `agent-cli report-run` (phase-b/13) is the sibling of the new
  `agent-cli report-baseline`.
- **`agent_core/agents/`** — Product Understanding (drafts 01/03/12), Change Impact + Incident
  Learning (11), Feature Build (10 evidence). These already run in `cmd_open_dossier`; this spec
  captures their section output, it does not invoke them differently.
- **The fail-open spool** — `~/.agent-platform/spool/runs.jsonl` (phase-b/13). Add a sibling
  `baseline.jsonl` or extend the same flush; do not build a second spooling mechanism.

## Functional Behavior (proposed)

```
Onboard a repo (POST /api/orgs/{id}/repos/{repo_id}/onboard → agent-cli onboard-repo):
  … existing clone + index + product-rules steps …
  → NEW step "derive baseline": Product Understanding drafts sections 01, 03, 12
  → agent-cli report-baseline: for each section, POST derived text to the backend
      backend: sha256(normalize(text)); no existing row → INSERT version=1, status='observed'
                                        existing row, hash differs → version+1, text/hash updated, status stays 'observed'
                                        existing row, hash identical → no-op
  → GET …/baseline now returns 3 rows, all observed, version 1

Open a dossier against a PR (existing phase-d/06 flow):
  → Change Impact + Incident Learning run → section 11 text → report-baseline (observed)
  → Feature Build test-run evidence → section 10 text → report-baseline (observed)
  → a user claims a persona slot and opens a section_ratification gate on a section
  → user resolves the gate (approve) → that section: status='ratified',
       ratified_against_version = current version, ratified_by = resolver, ratified_at = now
  → reject → section stays 'observed'; no version change

Attempt to set status='ratified' by any other path → rejected (raises; test asserts).
Re-index later changes section 03's text → section 03 version 1→2, status back to/stays 'observed'.
  (What happens to a ratification signed against version 1 is unit D3 — NOT this spec.
   D1 leaves ratified_against_version=1 sitting next to version=2 and does nothing with it.)
```

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/baseline/sections` | Ingest one derived section (PAT auth, from `agent-cli report-baseline`): `{repo_connection_id, arc42_section, text, produced_by}`. Idempotent on content hash. |
| `GET` | `/api/orgs/{id}/repos/{repo_id}/baseline` | All baseline sections for the connection: `arc42_section`, `version`, `status`, `ratified_against_version`, `updated_at`. |
| `GET` | `/api/orgs/{id}/repos/{repo_id}/baseline/{arc42_section}` | One section incl. current `text`. |
| `POST` | `/api/baseline/sections/{id}/ratification` | Open a `section_ratification` approval for a section (records `persona`, target `version`). |
| existing | `POST /api/approvals/{id}/approve\|reject` | Reused to resolve the ratification gate — no new resolve endpoint. |

## Data Changes

New table **`baseline_sections`** (both backends), Alembic **`0017`**:

| Column | Type | Notes |
|---|---|---|
| `id` | text PK | |
| `tenant_id` | text NOT NULL | org scope, index |
| `repo_connection_id` | text NOT NULL | index; **one baseline per connection** |
| `arc42_section` | text NOT NULL | `"01"`…`"12"`; unique with `repo_connection_id` |
| `version` | integer NOT NULL | starts at 1, monotonic per row |
| `content_hash` | text NOT NULL | `sha256` of normalized text |
| `text` | text NOT NULL | derived arc42 prose — **not source** (ADR 0015 / ADR 0047 §3) |
| `status` | text NOT NULL | `observed` \| `ratified` (default `observed`) |
| `ratified_against_version` | integer NULL | set only on ratification |
| `ratified_by` | text NULL | resolver identity |
| `ratified_at` | text NULL | |
| `produced_by` | text NULL | drafting agent(s) |
| `created_at` / `updated_at` | text NOT NULL | |

`approvals`: add `section_ratification` to the allowed gate-type set (no new column — `persona`,
`resolved_by` from migration `0007` suffice; the target section + version go in the existing
payload/reference column, or a `baseline_section_id` FK if the table lacks one — check before adding).

**No** `Section`/correspondence/staleness graph. **No** change to `dossiers` or `dossiers.sections_json`.

### The invariant to encode in code, not prompt

> `status` transitions to `'ratified'` **only** inside the approval-resolve path for a
> `section_ratification` gate, and that path **must** write a non-null `ratified_against_version`
> equal to the section's `version` at resolve time. Every other write path asserts
> `status != 'ratified'` or is rejected. A test drives an ineligible update and asserts it raises.

## Contracts (proposed)

- **`observed` and `ratified` are distinct persisted states** and no API flattens them (ADR 0035).
- **Version is per-section**; a bump is a content-hash delta and nothing else (ADR 0047 §2).
- **Derivation runs in the runtime, ingest is receive-and-store** (ADR 0015).
- **Section text is prose, never a source dump** (ADR 0047 §3) — Review Note.
- **A missing row means "not derived"** — no placeholder rows (ADR 0047 §4).

## Risks & Open Questions

- **Only 01/03/12 are derivable at pure onboarding** (Product Understanding is repo-only; 11/10 need a
  PR). So the onboarding done-state is 3 rows, not 5. This is consistent with "partial is valid" — but
  a reviewer expecting 5 rows straight after onboarding will read it as a bug. Stated in Success
  Criteria explicitly.
- **Normalization of section text** (whitespace, trailing newline, agent boilerplate) must be
  deterministic or the hash churns on every re-derivation, staling nothing today but generating noise
  for D3 later. `tasks/01` pins the normalization and tests it (same text in → same hash).
- **`approvals` may have no FK suitable for pointing at a `baseline_sections` row.** Check the table;
  prefer the existing reference/payload column over a new one (A5/A7).
- **Head is `0015_approvals_assigned_to`** (phase-b/14, 2026-08-29); **P6 / `phase-b/11` now plans `0016`.** Confirm `uv run alembic heads` before writing `0017`.

## Implementation Plan

| Step | What | Files | Task |
|---|---|---|---|
| 1 | `baseline_sections` table + migration `0017`; store fns (`upsert_baseline_section` with the hash rule, `get_baseline_sections`, `get_baseline_section`) both backends | `agent_monitoring/migrations/versions/0017_*.py`, `db_sqlite.py`, `db_postgres.py`, `db.py` | 01 |
| 2 | Normalization helper + `sha256` hash; unit test: identical text → identical hash, changed text → new hash → `version+1` | `agent_monitoring/` (helper), tests | 01 |
| 3 | `POST /api/baseline/sections` ingest (PAT auth, idempotent on hash) | `agent_monitoring/api.py` | 01 |
| 4 | `agent-cli report-baseline` + fail-open spool (sibling of `report-run`) | `agent_core/cli.py` | 01 |
| 5 | New onboarding step: Product Understanding → 01/03/12 → `report-baseline` | `agent_core/cli.py::cmd_onboard_repo`, `RepoOnboarder` | 01 |
| 6 | Dossier/PR run: capture 11 (Change Impact + Incident Learning) and 10 (Feature Build evidence) → `report-baseline` | `agent_core/cli.py::cmd_open_dossier` | 02 |
| 7 | `section_ratification` gate type; `POST …/ratification` opener; resolve path denormalizes onto the row **and** enforces the invariant | `agent_monitoring/api.py`, `db_*.py`, migration `0017` (gate-type set) | 02 |
| 8 | Reject-ineligible-ratified-write guard + test | `db_*.py`, tests | 02 |
| 9 | `GET …/baseline` and `GET …/baseline/{section}` | `agent_monitoring/api.py` | 02 |
| 10 | Minimal SPA: baseline sections list with version + status badge on the repo/Settings surface | `agent_monitoring/frontend/src/…` | 02 |
| 11 | Close the loop: `docs/status/` entry, implementation-log entry, `map/` rows (new table → `04-data-contracts.md`; new routes → `05-surface-map.md`; new CLI subcommand + agent output edge) | docs | 02 |

## Decisions Required Before Implementation

**None — decision-complete.** All are resolved in [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
and the Verified Decisions below. A struck decision is closed; the rejected branch is named in
ADR 0047's *Rejected alternatives* — do not re-open one, do not take the cheaper branch.

## Verified Decisions

| # | Decision | By | Date |
|---|---|---|---|
| D1 | **Version is per-section**, not per-baseline. Each `baseline_sections` row has its own monotonic integer `version`; `ratified_against_version` points at a section version. No whole-baseline version/snapshot in this unit. | User | 2026-08-29 |
| D2 | **A version bumps iff the normalized section text changed** (`sha256` delta). No semantic materiality threshold, no agent judgement in the loop. Identical re-derivation is a no-op. Closes [ADR 0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) Q2. | User | 2026-08-29 |
| D3 | **D1 builds the baseline side + read API only.** The dossier keeps `dossiers.sections_json`; wiring a dossier amendment to a `baseline_sections` row is a follow-on unit. | User | 2026-08-29 |
| D4 | **Coverage = sections a built agent derives.** 01/03/12 (Product Understanding, at onboarding), 11 (Change Impact + Incident Learning) and 10 (Feature Build evidence) on the first dossier/PR run. Sections 02/04/05/06/07/08/09 get **no row** until a drafting agent exists — no placeholder rows, no third status. Closes [ADR 0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) Q3(coverage half). | User | 2026-08-29 |
| D5 | **Ratification is section-by-section, on demand, never forced by derivation.** Agent-derived sections are `observed`; a human signs a single section and the signature records the version. No "ratify the baseline" moment. | ADR 0035 + ADR 0047 §1 | 2026-08-29 |
| D6 | **Ratification reuses `approvals`** — new `section_ratification` gate type, existing `persona`/`resolved_by`; outcome denormalized onto the `Section` row. The per-stakeholder queue is unit S2. | ADR 0047 §5 (A5/A7) | 2026-08-29 |
| D7 | **Stored hosted-side as derived arc42 prose**, written only via a runtime → backend ingest call (ADR 0044 style), never computed hosted-side. No large source excerpts in section text. Closes [ADR 0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) Q3(storage half). | ADR 0047 §3 (ADR 0015) | 2026-08-29 |
| D8 | **D1 does nothing about staleness.** A `version` that has moved past a `ratified_against_version` is left sitting; computing/rendering/routing that is unit D3. No queue, no notification, no auto-clear (ADR 0039). | ADR 0047 §Consequences | 2026-08-29 |

## Constitutional Alignment

| Rule | How this spec complies |
|---|---|
| **Extend before create (A5/A7)** | Ratification reuses `approvals` + migration `0007`'s `persona`; store fns mirror the `dossiers` ones; ingest mirrors `POST /api/runs`; spool reuses phase-b/13's. |
| **Seam / ADR discipline (K1)** | The new persisted `observed`/`ratified` state model and the per-section version grain are recorded in [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) before any task file. |
| **Hosted app never executes (ADR 0015)** | Derivation runs in `agent-cli`; the backend receives and stores prose. |
| **Deterministic vs LLM (ADR 0006)** | The version-bump rule is a content hash — no model decides "material". |
| **Map is updated with the wiring** | Step 11 updates `04-data-contracts.md`, `05-surface-map.md`, and the feature/module edges. |

## Success Criteria

- [ ] `uv run alembic upgrade head` applies `0017`; `uv run alembic downgrade -1` reverses it cleanly (both backends).
- [ ] After `agent-cli onboard-repo` for a repo with an org/connection: `GET …/baseline` returns exactly **3** rows (01, 03, 12), every one `status = "observed"`, `version = 1`, `ratified_against_version = null`.
- [ ] Re-running onboarding with no repo change: still 3 rows, all `version = 1` (hash no-op verified).
- [ ] Editing a source file that changes section 03's derived text, then re-onboarding: section 03 `version = 2`, `status = "observed"`; 01 and 12 unchanged at `version = 1`.
- [ ] Opening a dossier against a PR: `GET …/baseline` gains rows 11 and 10, `observed`.
- [ ] Claiming the QA persona and resolving a `section_ratification` gate on section 10: section 10 `status = "ratified"`, `ratified_against_version` equals its `version` at resolve time, `ratified_by` set. Rejecting instead: stays `observed`.
- [ ] A direct store call setting `status = "ratified"` outside the resolve path **raises**; a test asserts this (criterion is the test, per K7 — the guard's test ships with the guard, not as new coverage of old code).
- [ ] `uv run pytest` — baseline count + the new tests, no regressions. Report the real number.
- [ ] `docs/constitution/product/map/04-data-contracts.md` has the `baseline_sections` contract; `05-surface-map.md` has the new routes; the implementation log has a dated entry.

## Review Notes

- **The version-bump rule must be a pure content-hash check.** If a task adds an "is this
  significant?" branch — LLM or heuristic — that is ADR 0047 §2 violated; reject it.
- **No stale-marking anywhere.** If a task makes a re-derivation touch, hide, re-queue, or annotate a
  ratification whose `ratified_against_version` is now behind, that is unit D3 leaking in — reject it
  (ADR 0039: nothing quietly clears or downgrades a decision).
- **`section_ratification` gating stays confined to `baseline_sections`.** If a task starts checking
  `persona` on unrelated `approvals` rows, that is R3 / ADR 0022 scope creep.
- **Section text must not carry pasted source.** Spot-check a derived section — arc42 prose, at most a
  short illustrative snippet (ADR 0015 / ADR 0047 §3).
- **A missing section row is correct, not a bug.** Seven sections have no agent; the baseline is
  legitimately 3–5 rows.
- **`observed` → `ratified` is the only status transition D1 builds.** There is no `stale`,
  `superseded`, `pending-review`, or `draft` status in this table yet — those are later units.
