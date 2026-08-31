# Task 02: The LLM interview, auto-detection, write-through, and ratification

**Spec:** [The product ontology & the onboarding interview](../spec-plan.md) — Implementation Plan step 2 (Planned Scope 5–8)
**Governing ADR:** [0071](../../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) §2, §4, §5
**Status:** built 2026-09-01 (one open item — see `docs/status/phase-d-implementation-log.md`) — the interview is not yet wired into a live `cmd_onboard_repo` run (no defined `product_profile_id` source); everything else is built and verified
**Depends on:** `tasks/01` built and verified. The interview must have a schema it cannot deviate from before it exists.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → the count `tasks/01` left.

**2. There are no forks.**
- **The model asks; it does not decide the schema** (VD1). An answer carrying a `field_key` not in the
  loaded artifact is **rejected**, not stored under a new key. Review Note 2.
- **Auto-detected values are proposed, never silently stored as confirmed** (ADR 0071 §2), even though
  confirming them automatically would make the progress bar move faster. Review Note 4.
- **Write-through, not duplication** (VD4). An answer whose `writes_through_to` names
  `org_runtime_config` or `repo_connections` is written **there** through the existing endpoint's
  validation; the profile records that it was asked and answered. Making the profile the authoritative
  home is Review Note 1 and fails the unit.
- **Ratification reuses the built path.** `approvals` + the `_approve_section_ratification`-shaped
  resolve. Do not build a second ratification mechanism (`N10`).
- **P7's `PUT /api/orgs/{id}/runtime-config` is not rewritten** to read from the profile (VD8).

**3. Traps specific to this task:**
- **`_sandboxed_env` strips `ANTHROPIC_*`.** If phase-b/29 `tasks/01` landed, the hosted onboarding
  span is sandboxed; the interview needs model credentials and must run **outside** that span, the
  same way baseline derivation does. Check which span you are in before assuming a key is available.
- **Resumability is a requirement, not a nicety** (Review Note 8). Reuse the input-gating idea from
  [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md):
  an unchanged field is not re-asked and makes no model call.
- **"I don't know" is a first-class answer state.** It records that the field was asked, leaves it
  unanswered for completeness, and must not be coerced into an empty string that looks answered.
- **The interview is a step in the existing `on_progress` callback**, not a second progress mechanism.
- **Measure the interview.** Question count and wall-clock to completion are required outputs of this
  task (spec §Risks) — instrument before you run it, not after.

**4. Do not add tests unless the Evaluation Criteria name them** (`K7`). They name three.

---

## Steps

1. **Auto-detection pass (deterministic, no LLM).** `detect_answers(clone_dir, codebase_map) -> dict[field_key, value]`
   for fields marked `detectable`: languages and frameworks from `codebase-map.json`, build/test
   commands from `package.json` / `pyproject.toml` / `Makefile`, CI pipelines from
   `.github/workflows/` / `azure-pipelines.yml` / `.gitlab-ci.yml`, containerisation from
   `Dockerfile` / `compose`. Each result is stored with `produced_by='auto'` and enters the review
   queue as **proposed** — never as confirmed.

2. **The interview engine.** `agent_core/onboarding_interview.py`:
   - Takes an `LLMClient` from `load_config(repo_root, agent="onboarding_interview")` (`A6`, `N4`).
   - Input document per turn is **deterministic**: the ontology's remaining required fields, the
     answers so far, the detected proposals, and the repo summary. Carries a `prompt_version`.
   - The model returns, for each turn, the field(s) it is asking about and the question text. Its
     output is **validated against the loaded ontology before anything is persisted**; an unknown
     `field_key` is rejected and logged, and the turn is retried once before failing the step.
   - Ordering: required before optional; a category the admin cannot answer is skippable and its
     fields stay in `missing_required`.
   - Prompts live in `agent_core/prompts/onboarding_interview/{system,user_template}.md`, following the
     existing prompt-template layout.

3. **Persist through the ingest path.** Answers reach hosted via
   `POST /api/profile/answers` (PAT-authenticated, the `POST /api/runs` / `POST /api/baseline/sections`
   pattern), fail-open to the existing `~/.agent-platform/spool/`. No second client, no second spool.

4. **Write-through.** After an answer is stored, if its field declares `writes_through_to`, call the
   authoritative surface: `org_runtime_config` fields go through the existing
   `PUT /api/orgs/{id}/runtime-config` validation path (so `_validate_binding_reference` still runs);
   repo facts go through the repo-connection path (so phase-b/29's `remote_url` validation still runs).
   **Never bypass those validators by writing the table directly.**

5. **Ratification gate.** A `profile_ratification` approval type, one gate **per category**, created
   when that category's required fields are all answered. Resolving it calls
   `ratify_profile_answers` from `tasks/01` — the sole writer of `status='ratified'` — recording
   `ratified_by` and `ratified_against_version`. Unassigned by default, admin-resolvable
   ([ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).

6. **Wire the interview as an onboarding step**, reported through `RepoOnboarder.run`'s existing
   `on_progress` callback as `"interview"`. It runs **after** the map is built (so detection has input)
   and does **not** change the baseline-derivation step in any way (Review Note 7).

7. **Instrument.** Emit question count, fields auto-detected, fields asked, fields answered, fields
   left unknown, and wall-clock. These go into the implementation-log entry.

---

## Evaluation Criteria

- [ ] An interview answer with a `field_key` absent from the loaded ontology is rejected and **not**
      stored. (test ships here)
- [ ] A detected value is stored with `produced_by='auto'` and `status='observed'`, and does **not**
      count toward `completeness.overall` until the admin confirms it. (test ships here)
- [ ] An `"I don't know"` answer leaves the field in `missing_required`. (test ships here)
- [ ] Re-running the interview with no changed inputs makes **zero** LLM calls and creates **zero** new
      answer versions — verified by a call counter on the stubbed client, not by inspection.
- [ ] An answer for a field declaring `writes_through_to: org_runtime_config` appears in
      `org_runtime_config` after the run, and the profile row records it as answered — the two are not
      two authoritative copies.
- [ ] Submitting a token-looking value for a binding field through the interview is rejected by the
      **existing** `_validate_binding_reference`, proving the write-through did not bypass it.
- [ ] No answer row reaches `status='ratified'` except through a resolved `profile_ratification`
      approval, and every ratified row has a non-null `ratified_against_version`.
- [ ] `git diff` shows no change to `BaselineDeriver`, its prompts, or the derived section set.
- [ ] The implementation-log entry records question count, auto-detected count, and wall-clock for one
      full interview run.
- [ ] `uv run pytest` ≥ baseline, and the three new tests pass.
