# Spec Plan: The product ontology & the onboarding interview

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D6 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d6--the-product-ontology-and-the-onboarding-interview)
**Depends on:** [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) / unit P7 (`org_runtime_config` — the write-through target) · [phase-d/06](../06-onboarding-and-first-run/spec-plan.md) (`onboarding_state`, the checklist this extends)
**Relates to:** [phase-b/29](../../phase-b/29-provider-agnostic-repo-access/spec-plan.md) / unit X3 — X3 decides *where* onboarding runs; this spec decides *what it asks*. Independent, but the interview lands in the runtime X3 makes the default.
**Governing ADR:** [ADR 0071](../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) — read it in full before this spec.
**Status:** `built` · 2026-09-01 · unit D6 · tests 377 · decisions closed 2026-09-01 · stream `agent-context` · [ADR 0071](../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) + [ADR 0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md). `tasks/01` (Planned Scope 1–4) and `tasks/02` (Planned Scope 5–8) **built and verified 2026-09-01**. `tasks/03` (Planned Scope 9–10: admin checklist + progress surface, prerequisite surfacing, onboarding sequence, and — closing the `tasks/02` open item — one product profile per org auto-provisioned and wired into `cmd_onboard_repo`) **built and verified 2026-09-01**. `repo_connections` write-through for the `repo_urls` field remains deferred (Planned Scope row 7 🟡). SPA not live-browser verified (no browser automation in the build sandbox) — `npm run build` + `pytest` green. See `docs/status/phase-d-implementation-log.md` for all three entries.

---

## Start here

- **What this delivers, in one sentence:** an authored, versioned ontology of everything we must know
  about a customer's product, an LLM-run interview that elicits it from an admin who may not be
  technical, and a hosted `product_profile` that stores the answers — with completeness measured
  against the schema and every answer ratified by a human.
- **Read before writing anything:** [ADR 0071](../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
  in full, [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (`observed` vs `ratified` — the rule this spec reuses, not a new one),
  [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  (how a ratifiable versioned record is already built — copy its shape),
  [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
  (the input-gated LLM pass — the interview reuses the gating idea),
  [ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
  (what `org_runtime_config` already owns — do not duplicate it),
  [knowledge-placement.md](../../../../vision/knowledge-placement.md), this spec's **Review Notes**,
  and the last two entries of [direction-wedge.md](../../../../status/direction-wedge.md).
- **Vocabulary, before you misread a file:** in this repo *ontology* has two meanings.
  [vision/spec-ontology.md](../../../../vision/spec-ontology.md) is the ISO 42010 **output** model —
  arc42 sections, personas, correspondence. **This spec is the input model**: what we must *learn*
  about a product before any workflow can run. They meet only where the profile later feeds drafting,
  which this spec does **not** build.
- **Test baseline:** record `uv run pytest` before the first edit. Expected **312 passed**
  (2026-08-31, after unit P7) — higher if phase-b/29 landed first. If yours differs, say so.
- **Task split:** `tasks/01` — the authored ontology artifact, the `product_profile` store + migration,
  deterministic completeness, and the read API. **No LLM.** `tasks/02` — the interview: LLM elicitation,
  repo auto-detection, write-through to the authoritative surfaces, the ratification gate.
  `tasks/03` — the admin-facing checklist and progress surface, and the written onboarding sequence.
- **Out of scope (named so a task does not drift into them):** feeding the profile into arc42 section
  drafting (a later unit — ADR 0071 § Consequences); any change to `BaselineDeriver` or the derived
  section set (D1); exporting anything back into a customer repository (open question #23); org-wide
  knowledge above the product ([knowledge-placement.md](../../../../vision/knowledge-placement.md)
  defers it); where onboarding executes (unit X3); a second config system (Review Note 1).

---

## Problem

Onboarding collects almost nothing. `RepoOnboarder.run` clones, builds `codebase-map.json`, *checks
whether* a `product-rules.md` exists, derives baseline sections 01/03/12, and indexes a docs bridge.
Everything a workflow actually needs is spread across surfaces an admin must find unaided —
`org_runtime_config`, `repo_connections`, connector configuration, Track C's cloud access, A6's
observability bindings — and **nothing asks them about anything**: not their infrastructure, not
their pipelines, not their environments, not who owns what.

So the admin guesses, clicks onboard, and learns what was missing from raw git stderr rendered into
`onboarding_state`. There is no elicitation, no completeness check, and no readable progress. For a
non-technical admin — which ADR 0045 explicitly allows, since the org admin is whoever joined first —
this is not an onboarding path at all.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | An **authored, versioned ontology artifact**: categories → fields, each with `required`, a plain-language question, an answer type, and `consumed_by` (which may be `none (v1)`) | ✅ | `tasks/01` — ADR 0071 §1/§3 |
| 2 | `product_profile` + `product_profile_answers` store, org- and product-scoped, versioned per answer | ✅ | `tasks/01` |
| 3 | **Deterministic** completeness: required-answered / required-total, overall and per category | ✅ | `tasks/01` — never model-reported (`A8`) |
| 4 | Read API for the ontology, the profile, and completeness | ✅ | `tasks/01` |
| 5 | LLM-run interview: phrasing, ordering, follow-ups, plain language for a non-technical admin | ✅ | `tasks/02` — the model never invents, renames or drops a field (ADR 0071 §1) |
| 6 | Auto-detection from the repo + codebase graph, surfaced as **proposed** answers to confirm | ✅ | `tasks/02` — never silently accepted |
| 7 | Write-through: an answer whose authoritative home is `org_runtime_config` or `repo_connections` is written there; the profile records that it was asked and answered | 🟡 | `tasks/02` — `org_runtime_config` built; `repo_connections` (repo_urls) deferred, see implementation log |
| 8 | Answers are `observed` until an admin ratifies; ratification reuses the `approvals` path | ✅ | `tasks/02` — ADR 0035/0047, not a new mechanism |
| 9 | Admin surface: category checklist, per-category and overall progress, what is still missing, in plain language | ✅ | `tasks/03` — `Settings.tsx::ProductProfilePanel` + prerequisite list in `OnboardingPanel` |
| 10 | The onboarding sequence written down in [docs/status/deployment.md](../../../../status/deployment.md) | ✅ | `tasks/03` — 2026-09-01 addendum, extends the P7 + D5 sequence |

## Existing System Fit

Names the exact things to reuse. A duplicate mechanism is the failure mode.

- **`agent_monitoring/migrations/versions/0017_baseline_sections.py`** — the template for a versioned,
  ratifiable, tenant-scoped record. `product_profile_answers` is its sibling; copy the column shape
  (`tenant_id`, monotonic `version`, `content_hash`, `status`, `ratified_against_version`,
  `ratified_by`, `ratified_at`, `produced_by`).
- **`agent_monitoring/api.py::_approve_section_ratification`** — the built path from an `approvals` row
  to a `ratified` record. Requirement 8 adds a gate type beside it; it does not build a second
  ratification mechanism.
- **`agent_monitoring/api.py`, `org_runtime_config` routes (~1778–1848)** and
  `_validate_binding_reference` (~719) — the authoritative home for cloud provider, secret binding,
  installation id, ADO org/project. Requirement 7 **writes through to these**, and the validation
  already there still applies.
- **`agent_core/baseline_deriver.py`** — the input-gated LLM pass (ADR 0048): deterministic input
  document, `prompt_version`, digest, skip when unchanged. The interview reuses the *gating* idea so a
  resumed interview does not re-ask what has not changed. It is **not** a second deriver.
- **`agent_core/models/client.py` (`LLMClient`) + `cli_config.py::load_config`** — the interview takes
  an `LLMClient` resolved with an `agent="onboarding_interview"` override, like every other agent
  (`A6`). No concrete client (`N4`).
- **`agent_core/agents/onboarding.py::RepoOnboarder.run` + its `on_progress` callback** — the interview
  is a step reported through the existing callback, not a parallel progress mechanism.
- **`agent_core/context/codebase_map_project.py` + `codebase-map.json`** — the source for
  auto-detection (languages, entry points, test layout). Read the generated map; do not re-scan.
- **`agent_core/hosted_client.py` + the phase-b/13 spool** — how the runtime reports answers to hosted.

## Functional Behavior (proposed)

```
Onboarding, after the map is built:
  → load ontology vN  [authored artifact, in-repo, versioned]
  → auto-detect what the repo can answer   [codebase-map.json, manifests, CI files]
      each detected value becomes a PROPOSED answer, status=observed, produced_by=auto
  → LLM interview loop, over the REMAINING required fields:
      model picks order + phrasing, asks in plain language, may follow up
      model MAY NOT add, rename or drop a field
      each answer  → product_profile_answers, status=observed, produced_by=interview
      each answer whose home is elsewhere → ALSO written through to that home
  → completeness computed deterministically from the schema
  → admin reviews; ratification opens an approvals gate per category
      resolved → status=ratified, ratified_against_version recorded
  → checklist shows: answered/total per category, what is missing, what needs a signature
```

## API Contract (proposed)

| Route | Purpose |
|---|---|
| `GET /api/ontology[?version=]` | The authored schema — categories, fields, questions, required flags. Any member may read |
| `GET /api/orgs/{org_id}/products/{product_id}/profile` | The profile with each answer's value, status, version |
| `GET /api/orgs/{org_id}/products/{product_id}/profile/completeness` | `{overall, by_category, missing_required[]}` — computed, never stored |
| `POST /api/profile/answers` | PAT-authenticated runtime ingest of interview answers (the `POST /api/runs` / `POST /api/baseline/sections` pattern) |
| `POST /api/orgs/{org_id}/products/{product_id}/profile/ratify` | Opens the per-category ratification gate; resolution flows through the existing approvals path |

## Data Changes

One additive Alembic revision. **Take the next free revision — run `uv run alembic heads` at task
start** (`0026_org_runtime_config` was head on 2026-08-31; phase-b/29 `tasks/03` also takes one).

| Table | Columns | Notes |
|---|---|---|
| `product_profiles` | `id`, `tenant_id`, `org_id`, `name`, `ontology_version`, `created_at`, `updated_at` | One per product. A product may span repos; `repo_connections` rows associate to it |
| `product_profile_answers` | `id`, `tenant_id`, `product_profile_id`, `field_key`, `value_json`, `version`, `content_hash`, `status`, `ratified_against_version`, `ratified_by`, `ratified_at`, `produced_by`, `created_at`, `updated_at`, `UNIQUE(product_profile_id, field_key)` | Mirrors `baseline_sections` deliberately |

**No credential is ever stored as an answer.** A field whose value is a secret stores a *reference*
resolved through `SecretResolver`, and the write path rejects a token-looking value exactly as
`_validate_binding_reference` does.

## Contracts (proposed)

- **The ontology artifact is data, not code** — a checked-in structured file with a `version`, loaded
  and validated at startup. Changing it is an authored edit plus a version bump.
- **Every field declares `consumed_by`** — the workflow that reads it, or the literal `none (v1)`.
  ADR 0071 §3 accepts unused fields; this makes the set queryable so it can be pruned on evidence.
- **`field_key` is stable forever.** Renaming a key orphans stored answers; a superseded field is
  marked superseded in the artifact, never renamed.
- **Which surface hosts the conversation** (`tasks/03` Step 3, resolving the §Risks open item):
  the **elicitation runs in the execution runtime**, non-interactively — `OnboardingInterview` drives
  an `LLMClient` turn loop over the repo context + the authored ontology during `cmd_onboard_repo`
  and reports proposed/answered fields via `POST /api/profile/answers`. The **admin's surface is the
  hosted web app** — `Settings.tsx::ProductProfilePanel` — where they review the category checklist,
  see what auto-detection proposed vs. what is still missing (by plain-language label), confirm or
  correct, and ratify per category through the approval inbox. There is no interactive chat widget in
  v1; a real-time admin ↔ model conversation surface, if it proves needed, is a later unit
  ([ADR 0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
  scopes the profile grain; the conversation surface is out of its scope).

## Risks & Open Questions

| Risk | Handling |
|---|---|
| **Interview length** — the full model (ADR 0071 §3) is long, and a long interview loses customers | The single biggest adoption risk in this spec. `tasks/02` **must measure** question count and wall-clock to completion and record both in the implementation log. Mitigations in scope: aggressive auto-detection, required-first ordering, resumability. Trimming the schema is a later decision on that evidence |
| The model invents or drops a field | `tasks/02` validates every answer against the loaded schema before persisting; an unknown `field_key` is rejected, not stored |
| The profile drifts into a second config system | Requirement 7 + Review Note 1. A field whose authoritative home exists elsewhere is written through; the profile is not the source |
| `product_id` grain — one org, several products, repos spanning them | `tasks/01` makes the profile a first-class row with repos associating to it. **No sub-org concept** ([ADR 0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)) |
| A non-technical admin cannot answer an infrastructure question | Accepted and expected. `tasks/02` supports "I don't know" as a first-class answer state that leaves the field unanswered and visible, rather than forcing a wrong value |
| Interview runs in the runtime, but the admin is in the web app | `tasks/03` must state which surface the admin actually uses. The runtime does auto-detection and reports; the *conversation* surface is the web app unless the task argues otherwise with evidence |

## Implementation Plan

1. The authored ontology artifact, the store, deterministic completeness, the read API — `tasks/01`.
2. The LLM interview, auto-detection, write-through, ratification — `tasks/02`.
3. The admin checklist + progress surface, and the written onboarding sequence — `tasks/03`.

## Decisions Required Before Implementation

**None.** All decisions are closed by [ADR 0071](../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md).
A task that reads like a fork is a defect in the task file — see *Verified Decisions*.

## Verified Decisions

| # | Decision | Where |
|---|---|---|
| VD1 | The ontology is authored by us and versioned; the model never invents, renames or drops a field | ADR 0071 §1 |
| VD2 | The LLM owns phrasing, ordering, follow-ups and auto-detection within that fixed schema | ADR 0071 §2 |
| VD3 | v1 covers the **full** product knowledge model, including fields with no reader today; each field records `consumed_by` | ADR 0071 §3 |
| VD4 | Answers land in a new `product_profile` store; `org_runtime_config` and `repo_connections` stay authoritative for the facts they already own | ADR 0071 §4 |
| VD5 | LLM drafts, admin ratifies; an answer is `observed` until signed | ADR 0071 §5 |
| VD6 | Holding the profile is not holding customer source; ADR 0015 is clarified, not superseded | ADR 0071 §6 |
| VD7 | Progress and completeness are computed from the schema, never model-reported | ADR 0071 §7 |
| VD8 | P7's `PUT /api/orgs/{id}/runtime-config` is not rewritten to read from the profile | ADR 0071 §4 |

## Constitutional Alignment

- `A5` — extends `RepoOnboarder`'s existing step/callback structure and `api.py`; the new modules are
  the ontology loader and the interview. No new service (`N9`).
- `A6` / `N4` — the interview types against `LLMClient` and resolves through `load_config`.
- `A7` — store functions added to `db.py`, `db_sqlite.py` and `db_postgres.py` together.
- `A8` — completeness is deterministic; only the conversation is the model's.
- `A13` / `N3` — a secret-valued answer stores a reference, resolved through `SecretResolver`.
- `A15` — ADR 0071 §3 states the accepted cost of the fuller schema rather than discovering it later.
- `K3` — the `/api/ontology` and `/api/…/profile` route families and the new CLI surface are
  ADR-recorded.
- `K7` — tests only where the Success Criteria name them.

## Success Criteria

- `GET /api/ontology` returns the authored schema with a version, and every field carries `required`,
  a plain-language question, and `consumed_by`.
- A fresh product profile reports `completeness.overall == 0`; after answering every required field it
  reports `1.0`; the number is derived from the schema, not stored.
- An interview answer with an unknown `field_key` is rejected.
- An answer whose home is `org_runtime_config` appears **there**, and the profile records it as asked —
  the value is not duplicated as an authoritative second copy.
- No answer row reaches `status = 'ratified'` without a resolved approval and a
  `ratified_against_version`.
- A secret-shaped answer value is rejected with the same message class as
  `_validate_binding_reference`.
- An admin can see, in the SPA, what is answered, what is missing, and what awaits their signature.
- Question count and time-to-complete for one full interview are recorded in the implementation log.
- `uv run pytest` passes at or above the recorded baseline.

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A second config system is the failure mode of this whole unit.** If the diff makes
   `product_profile_answers` the authoritative home for cloud provider, secret binding, installation
   id, ADO org/project or the repo list, it is wrong however well it tests (VD4). The profile records
   *that it was asked*; the value lives where P7 put it.
2. **"LLM-run interview" does not mean the LLM decides the schema.** If the model can emit a
   `field_key` that is not in the loaded artifact and it gets stored, VD1 is broken and completeness
   becomes unverifiable.
3. **Completeness must not be a number the model reports.** `A8`. It is computed from the schema and
   the stored answers, or it is wrong.
4. **An auto-detected value that is stored without the admin confirming it is a defect** (ADR 0071 §2),
   even though it makes the progress bar move faster.
5. **`status='ratified'` written anywhere except the approvals-resolve path** repeats the exact bug
   ADR 0047 §7 built a guard against. Reuse the guard; do not write a second writer.
6. **A `field_key` rename in a later edit silently orphans answers.** The Contracts section forbids it;
   check any ontology edit for renames rather than supersessions.
7. **Do not let this spec draft arc42 prose.** Feeding the profile into section drafting is a later
   unit. A diff touching `BaselineDeriver`, the prompt templates, or the derived section set has
   drifted out of D6.
8. **The interview must be resumable and idempotent.** An admin who closes the tab and returns must not
   be re-asked what they answered — this is what the ADR 0048 gating idea is being reused for.
