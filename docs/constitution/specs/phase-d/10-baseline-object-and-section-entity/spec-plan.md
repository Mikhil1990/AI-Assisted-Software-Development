# Spec Plan: The Baseline Object & the `Section` Entity

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D1 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d1--the-baseline-object-and-the-section-entity). **First link of three chains: D1→D3, D1→D4, D1→D5.**
**Depends on:** [phase-d/06](../06-onboarding-and-first-run/spec-plan.md) (the dossier that amends this; migration `0007`, `dossiers` table)
**Extends:** [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md) (reporting-to-backend pattern via [phase-b/13](../../phase-b/13-native-skill-runs-reach-history/spec-plan.md) / [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md))
**Governing ADRs:** [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(the object) and [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(what produces the text) — read both before this spec.
**Status:** **built 2026-08-29** — all three task files (`tasks/03`, `tasks/01`, `tasks/02`) built and
verified; `uv run pytest` **145 passed**. Postgres migrations/store branches and live-model derivation
are dialect-neutral / stub-verified only (no local PG, no provider creds) — noted per task in the
implementation log. Decisions closed 2026-08-29 (two Mode A sessions — ADR 0047 + Verified Decisions
D1–D8; then ADR 0048 + Verified Decisions D9–D12 after step 6 reopened).
**Build progress (2026-08-29):** `tasks/01` **steps 1–5 built and verified** — the `baseline_sections`
table (Alembic `0017`, rebased onto `0016`), the normalization/hash helper, the store fns (both
backends), `POST /api/baseline/sections`, and `agent-cli report-baseline`. Step 6 was reopened and
closed by [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md):
no built agent emits arc42 prose, so a thin `BaselineDeriver` helper runs an input-gated LLM drafting
pass per section. **`tasks/03` built & verified 2026-08-29** — `agent_core/baseline_deriver.py`, the
5 prompt templates, `baseline_sections.input_digest` (Alembic `0018`), `GET
/api/baseline/sections/digest`, and `cli.derive_and_report_baseline_section` (the input-gate).
`uv run pytest` 142 → 144. **`tasks/01` step 6a built & verified 2026-08-29** —
`RepoOnboarder.run(derive_baseline=…)` + `cli._derive_onboarding_baseline_sections` draw 01/03/12
through the input-gated deriver during the org-scoped onboard, with the LLM-config **hard-fail** (D11);
pytest still 144. **`tasks/02` built & verified 2026-08-29** — `cmd_open_dossier` derives 11/10 from
the Change Impact + Incident Learning / Feature Build outputs (best-effort); the `section_ratification`
`approvals` gate type (app-level, no migration), `POST …/{id}/ratification` opener,
`api._approve_section_ratification` resolve path (denormalizes + refuses a stale gate with `409`),
`db.ratify_baseline_section` as the sole `'ratified'` writer + the `upsert` `status`-guard
(`ValueError`, test ships), `GET …/baseline[/{arc42_section}]` read routes, `Settings.tsx::BaselinePanel`
(display-only). `uv run pytest` 144 → **145**. **Unit D1 is complete.** See the five 2026-08-29
phase-d implementation-log entries and [direction-wedge.md](../../../../status/direction-wedge.md).

---

## Start here

- **What this delivers, in one sentence:** a stored, versioned `baseline_sections` table — one row per
  arc42 section a *built* agent derives (01/03/12 at onboarding; 11/10 on the first dossier/PR run) —
  each `observed` on derivation, each version bumped only when its normalized text changes, and a
  ratification path (reusing `approvals`) that **rejects any attempt to mark a section `ratified`
  without a human signature and a `ratified_against_version`**.
- **Read before writing anything:** [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  and [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
  in full, [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (`observed` vs `ratified`), [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  (no at-rest source; hosted app never computes), [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)
  (narrative is the LLM's job; scoring is not), this spec's **Review Notes**, and the last two
  entries of [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **≈137 passed**
  (post phase-b/10 / unit S1, 2026-08-29). `phase-b/14` / unit S2 built revision **`0015`**
  (`approvals.assigned_to`) on 2026-08-29 — the actual current head is `0015_approvals_assigned_to`,
  and the baseline is **140 passed**. `phase-b/11` (unit P6) has an unbuilt plan now claiming
  **`0016`**; this spec takes **`0017`**, down-revision = whatever `uv run alembic heads` reports at
  task start (`0015` if P6 has not landed, `0016` if it has). Verify the head before writing.
- **Task split:** `tasks/03` (build first) — the `BaselineDeriver` helper, per-section prompt
  templates, the `input_digest` column + migration, `GET /api/baseline/sections/digest`, the runtime
  gate (ADR 0048). `tasks/01` — schema + ingest path (steps 1–5 **built**); step 6 wires the deriver
  into onboarding (01/03/12), which now **requires LLM credentials**. `tasks/02` — the dossier/PR run
  writes 11/10 via the deriver, the ratification gate + guard, the read API, minimal SPA surface.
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
| 1 | A `baseline_sections` table, both DB backends, Alembic `0017`, additive | ✅ Built 2026-08-29 | `tasks/01` |
| 2 | Onboarding derives sections 01/03/12 → one `observed` row each, `version = 1` | ✅ Built 2026-08-29 | `tasks/01` step 6a — `RepoOnboarder.run(derive_baseline=…)` + `cli._derive_onboarding_baseline_sections`; onboarding hard-fails without LLM creds (D11) |
| 3 | First dossier/PR run derives sections 11 (Change Impact + Incident Learning input) and 10 (Feature Build evidence input) → `observed` rows | ✅ Built 2026-08-29 | `tasks/02` step 6b — `cli._derive_dossier_baseline_section` in `cmd_open_dossier`, best-effort, wiring verified; full-clone e2e not run (no creds) |
| 4 | Re-derivation bumps `version` **iff** `sha256(normalized_text)` changed; identical text is a no-op | ✅ Built 2026-08-29 | `tasks/01` |
| 5 | Derived text reaches the backend via a PAT-authenticated ingest call, fail-open-spooled (ADR 0044 style) | ✅ Built 2026-08-29 | `tasks/01` |
| 5a | `BaselineDeriver` helper (`agent_core/baseline_deriver.py`) + per-section prompt templates; input-gated LLM pass — identical deterministic inputs make **no** LLM call and bump **no** version (ADR 0048) | ✅ Built 2026-08-29 | `tasks/03` |
| 5b | `baseline_sections.input_digest` column (Alembic `0018`, nullable) + `GET /api/baseline/sections/digest` + `report-baseline` `--input-digest` + `cli.derive_and_report_baseline_section` pre-draft digest check | ✅ Built 2026-08-29 | `tasks/03` |
| 6 | `section_ratification` gate type on `approvals`; ratifying denormalizes `status`/`ratified_against_version`/`ratified_by`/`ratified_at` onto the row | ✅ Built 2026-08-29 | `tasks/02` — app-level gate type (no migration), `api._approve_section_ratification` |
| 7 | A write path that sets `status = 'ratified'` without a resolved `section_ratification` approval **and** a non-null `ratified_against_version` is rejected | ✅ Built 2026-08-29 | `tasks/02` — `upsert_baseline_section(status=…)` raises `ValueError`; `db.ratify_baseline_section` is the sole writer; guard test ships |
| 8 | `GET` read API: the baseline for a repo connection, and one section with its version + status | ✅ Built 2026-08-29 | `tasks/02` — `GET /api/orgs/{id}/repos/{repo_id}/baseline[/{arc42_section}]`, org-scoped |
| 9 | Minimal SPA surface: the baseline sections for a connected repo, each showing version + `observed`/`ratified` | ✅ Built 2026-08-29 | `tasks/02` — `Settings.tsx::BaselinePanel`, display-only (ratify via the approval inbox) |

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
- **`agent_core/agents/`** — Product Understanding (structured context for 01/03/12), Change Impact +
  Incident Learning (input for 11), Feature Build (test-run evidence for 10). These already run in
  `cmd_open_dossier`; **none of them emit arc42 prose** (the premise the first draft of this spec got
  wrong). This spec assembles their *outputs* into a per-section input document and hands it to the
  new `BaselineDeriver` (ADR 0048), which runs the LLM pass — it does not invoke the agents
  differently.
- **`agent_core/models/client.py` (`LLMClient`) + `agent_core/cli_config.py::load_config`** — the
  `BaselineDeriver` takes an `LLMClient` resolved via `load_config(repo_root, agent="baseline_deriver")`,
  the same per-agent override seam every other agent uses. No concrete client assumption.
- **`agent_core/prompts/change_impact/{system,user_template}.md`** — the template layout the new
  `agent_core/prompts/baseline/<section>/{system,user}.md` files mirror; each carries a
  `prompt_version` used in the input digest.
- **The fail-open spool** — `~/.agent-platform/spool/runs.jsonl` (phase-b/13). Add a sibling
  `baseline.jsonl` or extend the same flush; do not build a second spooling mechanism.

## Functional Behavior (proposed)

```
Onboard a repo (POST /api/orgs/{id}/repos/{repo_id}/onboard → agent-cli onboard-repo):
  … existing clone + index + product-rules steps …
  → onboarding loads LLM config; NO credentials → onboarding FAILS (exit 1) — ADR 0048 §4
  → NEW step "derive baseline", for each of sections 01, 03, 12:
      assemble_input_document(section)  [deterministic — PU context, product-rules, README, map]
      input_digest = sha256(canonical_json(input_doc) + "\n" + prompt_version)
      agent-cli report-baseline:
        → GET /api/baseline/sections/digest  — stored digest == input_digest? → SKIP (no LLM call)
        → else BaselineDeriver.derive(section, input_doc) → arc42 prose
        → POST /api/baseline/sections {…, text, input_digest}
            backend: stored input_digest == incoming → NO-OP (no version bump, any text)
                     else → sha256(normalize(text)); no row → INSERT version=1 status='observed'
                            hash differs → version+1, text/hash/input_digest updated, status unchanged
                            hash identical → update input_digest only, no version bump
  → GET …/baseline now returns 3 rows, all observed, version 1

Open a dossier against a PR (existing phase-d/06 flow):
  → Change Impact + Incident Learning run → assemble input doc for 11 → BaselineDeriver → report-baseline (observed)
  → Feature Build test-run evidence → assemble input doc for 10 → BaselineDeriver → report-baseline (observed)
     (same GET-digest / input-gate as onboarding; cmd_open_dossier already hard-fails without a model)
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
| `POST` | `/api/baseline/sections` | Ingest one derived section (PAT auth, from `agent-cli report-baseline`): `{repo_connection_id, arc42_section, text, produced_by, input_digest}`. Idempotent: no-op when stored `input_digest` matches; else the content-hash rule. |
| `GET` | `/api/baseline/sections/digest` | `{input_digest, version}` for one section (PAT auth, by `repo_connection_id` + `arc42_section`); `404` if no row. The runtime's pre-draft gate (ADR 0048 §2) — a match means skip the LLM pass. |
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
| `produced_by` | text NULL | `baseline-deriver:<source-agent(s)>` |
| `input_digest` | text NULL | `sha256` of the canonical-JSON input document + `prompt_version` (ADR 0048 §2). Nullable + **added by a later additive migration** (`0017` shipped without it); null → fall through to the content-hash rule |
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
- **Section text is drafted by an LLM in the runtime, ingest is receive-and-store** (ADR 0015 /
  ADR 0048). The `BaselineDeriver` is a helper, not a seventh agent, not in the capability card.
- **Derivation is input-gated** (ADR 0048 §2): identical deterministic input document + `prompt_version`
  → no LLM call (runtime skips on a digest GET match) and no version bump (backend no-ops on a stored
  `input_digest` match). Churn is bounded to real repo change.
- **Onboarding requires LLM credentials** (ADR 0048 §4) — the derive step hard-fails without a model,
  matching `cmd_open_dossier`'s section-11 behaviour.
- **Section text is prose, never a source dump** (ADR 0047 §3) — Review Note.
- **A missing row means "not derived"** — no placeholder rows (ADR 0047 §4).

## Risks & Open Questions

- **Only 01/03/12 are derivable at pure onboarding** (11/10 need a PR). So the onboarding done-state
  is 3 rows, not 5. Consistent with "partial is valid" — stated in Success Criteria explicitly.
- **The input document must itself be deterministic** or input-gating leaks: `codebase-map.json`
  regenerates every onboard, so the slice fed into the digest must be canonicalised (sorted keys,
  no timestamps, stable ordering) the same way `normalize_section_text` canonicalises the output.
  `tasks/03` pins and tests this (same repo state → same `input_digest`).
- **LLM output is not deterministic**, so when the input document *does* move, the re-drafted prose
  will differ and `version` bumps — that is correct (a real change). Input-gating only prevents the
  *no-change* re-index from churning.
- **`approvals` may have no FK suitable for pointing at a `baseline_sections` row.** Check the table;
  prefer the existing reference/payload column over a new one (A5/A7). `tasks/02`.
- **Migration head:** `0017_baseline_sections` is built. `tasks/02` (gate type) and `tasks/03`
  (`input_digest`) each take the next free revision — confirm `uv run alembic heads` at task start.

## Implementation Plan

**Build order: `tasks/03` → `tasks/01` step 6 → `tasks/02`.** Steps 1–5 are built (2026-08-29).

| Step | What | Files | Task |
|---|---|---|---|
| 1–5 | ✅ **Built 2026-08-29** — `baseline_sections` table + migration `0017`; `normalize_section_text` + `section_content_hash`; store fns both backends; `POST /api/baseline/sections`; `agent-cli report-baseline` + fail-open spool | (see 2026-08-29 impl-log) | 01 |
| D1 | `BaselineDeriver` (`agent_core/baseline_deriver.py`) + `agent_core/prompts/baseline/{01,03,12,11,10}/{system,user}.md` (each with a `prompt_version`); `assemble_input_document(section, …)` (deterministic, canonical JSON); `input_digest` helper | `agent_core/baseline_deriver.py`, `agent_core/prompts/baseline/…` | 03 |
| D2 | Additive migration: `baseline_sections.input_digest` (nullable text). `upsert_baseline_section` gains `input_digest`; stored-digest-match → no-op | `agent_monitoring/migrations/versions/00NN_*.py`, `db_*.py`, `db.py` | 03 |
| D3 | `GET /api/baseline/sections/digest` (PAT auth); `agent-cli report-baseline` pre-draft digest check (fail-open → draft) | `agent_monitoring/api.py`, `agent_core/cli.py`, `agent_core/hosted_client.py` | 03 |
| 6a | ✅ **Built 2026-08-29** — Onboarding step: load LLM config (**hard-fail if absent**), PU context → `assemble_input_document` → `BaselineDeriver` → `report-baseline` for 01/03/12. `RepoOnboarder.run` gains a `derive_baseline` callback; `cli._derive_onboarding_baseline_sections` is it | `agent_core/cli.py::cmd_onboard_repo`, `agent_core/agents/onboarding.py::RepoOnboarder` | 01 |
| 6b | Dossier/PR run: Change Impact + Incident Learning outputs → input doc for 11; Feature Build evidence → input doc for 10 → `BaselineDeriver` → `report-baseline` | `agent_core/cli.py::cmd_open_dossier` | 02 |
| 7 | `section_ratification` gate type; `POST …/ratification` opener; resolve path denormalizes onto the row **and** enforces the invariant | `agent_monitoring/api.py`, `db_*.py`, migration (gate-type set) | 02 |
| 8 | Reject-ineligible-ratified-write guard + test | `db_*.py`, tests | 02 |
| 9 | `GET …/baseline` and `GET …/baseline/{section}` | `agent_monitoring/api.py` | 02 |
| 10 | Minimal SPA: baseline sections list with version + status badge on the repo/Settings surface | `agent_monitoring/frontend/src/…` | 02 |
| 11 | Close the loop: `docs/status/` entry, implementation-log entry, `map/` rows (`04-data-contracts.md`, `05-surface-map.md`, the `BaselineDeriver` module edge + agent-output edges) | docs | 02 |

## Decisions Required Before Implementation

**None — decision-complete.** Resolved in [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
and [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
plus the Verified Decisions below. A struck decision is closed; the rejected branch is named in the
governing ADR's *Rejected alternatives* — do not re-open one, do not take the cheaper branch.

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
| D9 | **Section text is drafted by an LLM pass in the runtime**, not by any existing agent — none emits arc42 prose. A thin `BaselineDeriver` helper (`agent_core/baseline_deriver.py`) takes an `LLMClient` and per-section prompt templates; the loop agents' outputs are assembled into a deterministic input document that is the prompt input. Not a seventh agent, no capability card. | User + ADR 0048 §1/§3 | 2026-08-29 |
| D10 | **Drafting is input-gated.** `input_digest = sha256(canonical_json(input_document) + prompt_version)`. Runtime skips the LLM call on a `GET /api/baseline/sections/digest` match; backend `upsert_baseline_section` no-ops on a stored `input_digest` match (no version bump, any text). An unchanged re-index makes zero LLM calls and bumps no version — the churn ADR 0047 §2 rejected. `tasks/03`. | User + ADR 0048 §2 | 2026-08-29 |
| D11 | **`agent-cli onboard-repo` now requires LLM credentials** — the derive step hard-fails (exit 1) without a model, same as `cmd_open_dossier` for section 11. Fail-open-skip was rejected: a "successful" onboard with a silently empty baseline is the worse state. A deliberate behaviour change to a path that is LLM-free today. | User + ADR 0048 §4 | 2026-08-29 |
| D12 | **This stays inside spec `phase-d/10`** — `tasks/03` (deriver) is added, `tasks/01` step 6 + `tasks/02` are the callers. Not split into a dependent unit: the schema/ingest/CLI half is already built and verified. | User + ADR 0048 §Consequences | 2026-08-29 |

## Constitutional Alignment

| Rule | How this spec complies |
|---|---|
| **Extend before create (A5/A7)** | Ratification reuses `approvals` + migration `0007`'s `persona`; store fns mirror the `dossiers` ones; ingest mirrors `POST /api/runs`; spool reuses phase-b/13's. |
| **Seam / ADR discipline (K1)** | The persisted `observed`/`ratified` model and per-section version grain are in [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md); the new `BaselineDeriver` seam + input-gating + onboarding's LLM dependency are in [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md). |
| **Hosted app never executes (ADR 0015)** | Drafting runs in `agent-cli` via `BaselineDeriver`; the backend receives and stores prose. |
| **Deterministic vs LLM (ADR 0006)** | The version-bump rule and the input digest are content hashes — no model decides "material". The prose itself is narrative, which is the LLM's job. |
| **`LLMClient` seam** | `BaselineDeriver` takes an `LLMClient` from `load_config(repo_root, agent="baseline_deriver")` — no concrete client, per-agent override supported. |
| **Map is updated with the wiring** | Step 11 updates `04-data-contracts.md`, `05-surface-map.md`, and the feature/module edges. |

## Success Criteria

- [ ] `uv run alembic upgrade head` applies the `input_digest` migration; `downgrade -1` reverses it cleanly (both backends). (`0017` itself is built.)
- [ ] `agent-cli onboard-repo` with **no LLM credentials** → exits non-zero, onboarding-state shows the derive step failed, **no** baseline rows written.
- [ ] `assemble_input_document` is deterministic: same repo state → identical `input_digest` across two runs (test ships in `tasks/03`).
- [ ] After `agent-cli onboard-repo` (with a model) for a repo with an org/connection: `GET …/baseline` returns exactly **3** rows (01, 03, 12), every one `status = "observed"`, `version = 1`, `ratified_against_version = null`.
- [ ] Re-running onboarding with no repo change: still 3 rows, all `version = 1`, **and the run makes no LLM call for the baseline** (digest GET matched — assert via a stub/spy `LLMClient` or a call counter).
- [ ] Editing a source file that changes section 03's input document, then re-onboarding: section 03 `version = 2`, `status = "observed"`; 01 and 12 unchanged at `version = 1`.
- [x] Opening a dossier against a PR: `GET …/baseline` gains rows 11 and 10, `observed`. *(wiring verified; full e2e pending creds)*
- [x] Claiming the QA persona and resolving a `section_ratification` gate on section 10: section 10 `status = "ratified"`, `ratified_against_version` equals its `version` at resolve time, `ratified_by` set. Rejecting instead: stays `observed`.
- [x] A direct store call setting `status = "ratified"` outside the resolve path **raises**; a test asserts this (criterion is the test, per K7 — the guard's test ships with the guard, not as new coverage of old code).
- [ ] `uv run pytest` — baseline count + the new tests, no regressions. Report the real number.
- [x] `docs/constitution/product/map/04-data-contracts.md` has the `baseline_sections` contract; `05-surface-map.md` has the new routes; the implementation log has a dated entry.

## Review Notes

- **The version-bump rule must be a pure content-hash check.** If a task adds an "is this
  significant?" branch — LLM or heuristic — that is ADR 0047 §2 violated; reject it.
- **The LLM drafts prose; it never decides a version bump or a materiality threshold.** The
  `BaselineDeriver` returns text. Whether that text bumps `version` is `section_content_hash`, and
  whether the LLM even runs is the deterministic `input_digest` — both content hashes, no model in
  the loop (ADR 0048 §2).
- **Input-gating must actually gate.** If `tasks/03` ends with the LLM being called on every
  unchanged re-index (digest GET not wired, or `input_digest` not persisted), the churn ADR 0047 §2
  rejected is back — reject it. The "no LLM call on unchanged re-index" criterion is the check.
- **`BaselineDeriver` is not an agent.** No registry entry, no capability card, not a `ContextBus`
  loop stage. If a task adds it to `agent_core/agents/registry.py`, that is ADR 0048 §3 violated.
- **Onboarding's LLM hard-fail is intended.** If a task makes the derive step fail-open / skip when
  no model is configured, that contradicts D11 / ADR 0048 §4 — reject it.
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
