# Task 02: dossier/PR derivation of 11/10, the ratification gate + guard, the read API and SPA surface

**Spec:** [The Baseline Object & the `Section` Entity](../spec-plan.md) — Implementation Plan steps 6b–11
**Governing ADRs:** [0047](../../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
· [0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) (step 6b uses the `BaselineDeriver`).
**Depends on:** `tasks/03` **and** `tasks/01` step 6a done and verified — the table,
`upsert_baseline_section` (with `input_digest`), the ingest + digest endpoints, `agent-cli
report-baseline` and the `BaselineDeriver` all exist and pass.

## ⚠️ Before you start — address these first

**1. Re-record the baseline** (`uv run pytest`) at the count `tasks/01` left it at — read that from
the implementation-log entry `tasks/01` wrote, not from this file.

**2. The invariant this task exists to encode** (spec § *The invariant to encode in code, not
prompt*):

> `status` transitions to `'ratified'` **only** inside the approval-resolve path for a
> `section_ratification` gate, and that path **must** write `ratified_against_version` = the section's
> `version` at resolve time. Every other write path is rejected. A test drives an ineligible update
> and asserts it raises.

If `upsert_baseline_section` from `tasks/01` can be made to write `status='ratified'`, that is a bug
in this task — it must refuse.

**3. No forks, and two boundaries that will tempt a drift:**
- **No staleness behaviour.** A re-derivation that moves a section's `version` past a live
  `ratified_against_version` does **nothing** — no flag, no re-queue, no notification, no annotation.
  That is unit D3 ([ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md):
  nothing quietly clears or downgrades a decision either). If a step here touches a ratification on
  re-derivation, reject it.
- **`section_ratification` gating stays confined to `baseline_sections` rows.** Do not add a
  `persona` check to any other `approvals` gate type — that is R3 / [ADR 0022](../../../../../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
  scope, untouched here.

**4. Traps:**
- **`approvals` may already carry a reference/payload column** usable to point at the
  `baseline_sections` row + target version. Check the table (migration `0007` and later) before
  adding a `baseline_section_id` FK — extend before create (A5/A7).
- **Dossier derivation reuses the existing sequencing.** `cmd_open_dossier` already runs Change
  Impact + Incident Learning (11) and looks up an existing Feature Build run (10 evidence). You are
  capturing their section output and calling `report-baseline` — not invoking them differently.
- **Both backends, both `db.py` import lists** — same rule as `tasks/01`.

**5. Do not add tests unless the spec's Success Criteria name them.** The ratified-write guard test is
named — it ships with the guard. Run the full suite regardless.

---

## Steps

6b. **Capture sections 11 and 10 in the dossier/PR run.** In `cmd_open_dossier`: Change Impact +
   Incident Learning already run — take `context.change_impact_report`, `blast_radius_score`, the
   `IncidentRecord` list and blind spots, `assemble_input_document("11", …)`, then the
   `report-baseline` path (digest-GET skip → `BaselineDeriver.derive` → POST with `input_digest`),
   `produced_by="baseline-deriver:change-impact+incident-learning"`. When a successful Feature Build
   run for the PR is found, `assemble_input_document("10", feature_build_evidence=…)` → same path,
   `produced_by="baseline-deriver:feature-build"`. Both land `observed`. `cmd_open_dossier` already
   hard-fails without a model, so no new guard is needed here. **Do not** invoke the agents
   differently — you are consuming their existing outputs.

7. **`section_ratification` gate type.** Add it to the allowed `approvals` gate-type set (migration
   `0017` — the same revision, in its `upgrade` alongside the table, if the set is enforced in the
   schema; otherwise in the app-level constant). New endpoint
   `POST /api/baseline/sections/{id}/ratification` opens an `approvals` row: records `persona`
   (self-service claim, same mechanism as the dossier — ADR 0022), the `baseline_section_id`, and the
   section's **current `version`** as the target.

8. **Resolve path denormalizes + enforces.** Extend the existing
   `POST /api/approvals/{id}/approve|reject` handling for `section_ratification`:
   - **approve** → set the section `status='ratified'`, `ratified_against_version` = the target
     version recorded at gate-open time (assert it still equals the row's current `version`; if the
     section moved since, the gate is stale-on-arrival — **reject the resolve with a clear error**,
     do not silently ratify against the old version), `ratified_by` = resolver, `ratified_at` = now.
   - **reject** → section stays `observed`; no version change; the `approvals` row closes as rejected.
   This is the **only** code path that may write `status='ratified'`.

9. **The guard.** Every other write to `baseline_sections` (i.e. `upsert_baseline_section` and any
   direct store helper) asserts the incoming/resulting `status != 'ratified'` unless called from the
   resolve path — raise `ValueError` otherwise. Ship a test that calls `upsert_baseline_section` (or a
   direct update) attempting `status='ratified'` and asserts it raises.

10. **Read API.**
    - `GET /api/orgs/{id}/repos/{repo_id}/baseline` → list of
      `{arc42_section, version, status, ratified_against_version, updated_at}`.
    - `GET /api/orgs/{id}/repos/{repo_id}/baseline/{arc42_section}` → the above plus `text`.
    Cookie/PAT auth, org-scoped (the standard `require_*` dependency).

11. **Minimal SPA surface.** On the repo/Settings surface, a "Baseline" panel: the section rows, each
    with its arc42 number, `v{version}`, and an `observed` / `ratified` badge (visually distinct —
    ADR 0035). If ratified, show `ratified against v{n}`. No editing, no ratify button required for v1
    (the gate is opened/resolved through the existing approval inbox) — display only is acceptable if
    a ratify affordance is more than a small addition; state which you did.

12. **Close the loop.** `docs/status/` dated entry; `docs/status/phase-d-implementation-log.md` entry
    per § 2.3.1; `docs/constitution/product/map/04-data-contracts.md` gains the `baseline_sections`
    contract and the `section_ratification` gate type; `map/05-surface-map.md` gains the new routes
    and the `agent-cli report-baseline` subcommand; the feature/module edge for "Product
    Understanding / Change Impact / Incident Learning / Feature Build → baseline section" is added.
    Flip the spec's **Status** line to *built <date>* when every Success Criterion is met.

---

## Evaluation Criteria

- [x] Opening a dossier against a PR adds `baseline_sections` rows `11` and `10`, both `status='observed'`. *(wiring built + verified against the identical tasks/01 step-6a path; full-clone e2e not run — no LLM creds in env)*
- [x] `POST /api/baseline/sections/{id}/ratification` opens an `approvals` row with `gate_type='section_ratification'`, the claiming `persona`, and the section's current `version` recorded as target.
- [x] Approving that gate through `POST /api/approvals/{id}/approve`: the section is `status='ratified'`, `ratified_against_version` == the target version, `ratified_by` == resolver, `ratified_at` set.
- [x] Rejecting instead: section stays `observed`, no version change.
- [x] If the section's text changes (version bumps) **between** gate-open and resolve, approving the now-stale gate is **refused** with an error — it does not ratify against the old version.
- [x] A direct `upsert_baseline_section` / store call attempting `status='ratified'` **raises** (test ships here).
- [x] `GET …/baseline` returns all rows with `version` + `status`; `GET …/baseline/{section}` includes `text`. Both are org-scoped — another org's token gets `403`/empty.
- [x] A re-index that bumps a ratified section's `version` leaves `ratified_against_version` untouched and triggers **no** notification, queue entry, or flag (grep the diff for any such call — there must be none).
- [x] `section_ratification` `persona` checks appear on no other gate type (grep).
- [x] The SPA shows each baseline section with its version and an `observed`/`ratified` badge.
- [x] `uv run pytest` — prior count + the guard test, no regressions. **144 → 145 passed.**
- [x] `map/04-data-contracts.md` and `map/05-surface-map.md` updated; implementation-log entry appended; spec Status line flipped.
