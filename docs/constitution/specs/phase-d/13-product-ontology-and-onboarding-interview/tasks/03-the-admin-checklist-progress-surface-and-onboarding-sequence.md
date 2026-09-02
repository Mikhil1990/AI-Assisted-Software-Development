# Task 03: The admin checklist, the progress surface, and the written onboarding sequence

**Spec:** [The product ontology & the onboarding interview](../spec-plan.md) — Implementation Plan step 3 (Planned Scope 9–10)
**Governing ADR:** [0071](../../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) §7
**Status:** built and verified 2026-09-01 — see `docs/status/phase-d-implementation-log.md`
**Depends on:** `tasks/01` and `tasks/02` built and verified.
**Closes the unit.** When this task's criteria are met, flip the spec's Status line to `built`.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → the count `tasks/02` left.

**2. There are no forks.**
- **Progress comes from `GET …/profile/completeness`** (VD7). The SPA does not compute its own number
  and does not display one the model produced (`A8`, Review Note 3).
- **Ratification happens in the approval inbox**, which already exists. This surface *links* to it;
  it does not add a second place to sign (`N10`). `Settings.tsx::BaselinePanel` (display-only, D1) is
  the precedent to follow.

**3. Traps specific to this task:**
- **Decide and state which surface hosts the conversation.** The spec's §Risks names this as open for
  this task: the runtime does detection and reports, but the admin is in the web app. Write the answer
  into the spec's Contracts section as part of this task — do not leave it implied by the code.
- **This is `frontend-ux`-shaped work inside an `agent-context` unit.** That is fine; the session still
  writes **one** diary entry, in the phase-d implementation log, naming its stream
  ([ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
- **Plain language is a requirement, not polish.** The admin may be non-technical (ADR 0045 — the admin
  is whoever joined first). A checklist that says `secrets_manager_arn missing` has failed this task;
  it must say what to go and get, and where.
- **`onboarding_state` already drives a checklist** (phase-d/06). Extend that surface; do not build a
  second one beside it.

**4. Do not add tests unless the Evaluation Criteria name them** (`K7`). They name none — verify this
task against the live SPA and record the signals you used.

---

## Steps

1. **Checklist view.** Per ontology category: answered / required, what is missing (by `label`, not by
   `field_key`), and whether the category awaits a signature. Sourced from
   `GET …/profile/completeness` and `GET …/profile`.

2. **Progress indicator.** Overall completion from the same endpoint. A category shows one of:
   `not started` · `in progress` · `awaiting your signature` · `ratified`.

3. **Prerequisite surfacing — the point of the unit.** Before an onboard can succeed, show the hard
   prerequisites and their live state: repo reachable, LLM credentials configured, runtime config
   complete, the secret-store binding readable, and (from phase-b/29) whether this connection is
   `local` or `hosted` and what the admin must run. **The admin learns what is missing here, not from
   a git error.**

4. **Legacy-credential warning.** If phase-b/29 `tasks/01`'s `credential_in_url` flag is set for a
   connection, show it prominently with the rotate-and-re-enter instruction.

5. **Link to the approval inbox** for each category awaiting ratification. No signing in this view.

6. **Write the onboarding sequence** into [docs/status/deployment.md](../../../../../status/deployment.md),
   extending the sequence P7 added: create org → connect repo (with `execution_mode`) → runtime
   installed where required → interview → ratify → first run. State plainly which steps a
   non-technical admin can do alone and which need a developer.

7. **Update the map** — `docs/constitution/product/map/05-surface-map.md` for the new routes and
   `map/01-feature-map.md` for the new files. A surface changed, so the map changes (CLAUDE.md §3.1).

---

## Evaluation Criteria

- [ ] With a fresh profile, the SPA shows every category `not started` and overall `0%`; the number
      matches `GET …/profile/completeness` exactly (compare the rendered value against the raw
      response).
- [ ] After answering one category's required fields, that category shows `awaiting your signature` and
      links to the approval inbox; after resolving there, it shows `ratified`.
- [ ] The missing-items list names fields by their plain-language `label` and never by `field_key` —
      checked by reading the rendered list.
- [ ] The prerequisite panel correctly shows "LLM credentials not configured" for an org that has none,
      **before** any onboard is attempted.
- [ ] A connection whose stored `remote_url` contains embedded credentials shows the rotate warning.
- [ ] A `local` connection shows the exact command to run; a `hosted` one does not.
- [ ] `docs/status/deployment.md` contains the full sequence, and `map/05-surface-map.md` lists every
      route added by `tasks/01` and `tasks/02`.
- [ ] `uv run pytest` ≥ baseline.
- [ ] Spec Status line flipped to `built`, implementation-log entry appended (naming the stream),
      rollups regenerated.
