# 0147. `deployment_model` is derived from a local connect flow — never asked

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) removed per-repo execution modes. Any text here about a `local` connection, a local-mode command or onboarding that "runs local-first" no longer holds: servers read, Claude Code writes.
**Superseded in part by:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (2026-09-17) — §1–§2: there is no `deployment_model` to derive. §3–§5 stand.
**Date:** 2026-09-17
**Amended by:** [ADR 0148](0148-every-asked-enum-field-offers-other-and-free-text-matching-is-whole-word.md)
(2026-09-17) — §4's parenthetical "(every one left in the interview today)" was **false**:
three asked enum fields (`observability_provider`, `ticketing_system`, `notification_channel`)
had no `"other"` member, so typed answers to them were still rejected; and §4's raw-substring
normalization could silently store a wrong value against a single-letter code. The §4
mechanism stands; its premise is now enforced by a guard test and its matcher is whole-word
with an authored alias vocabulary.
**Amends:** [ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)
§1's field table (moves `deployment_model` from the "AI proposal / question" family to the
"written by the connect flows only — never asked" family, alongside `repo_access_model`) and
its own §2/§3 (the option-labels-at-display rule, restated below as a general boundary rule
rather than a per-field assumption).
**Upholds:** [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(onboarding runs local-first — `execution_mode` defaults to `local`), [ADR 0065](0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
(runtime routing config lives on `org_runtime_config`).
**Raised by:** a debugging session 2026-09-17 (`deployment-model-fix-brief.md`): App Insights
correlation `689f29a4db274454d7757bc6c471b229` shows `POST
/api/products/{product_id}/questions/{qid}/answer` returning `422:
deployment_model must be one of ['A', 'B', 'A-prime']` after the admin answered the AI-led
interview's `deployment_model` question with free text ("in our infrastructure which is gcp
cloud").

## Context

`deployment_model` picks which infrastructure runs VyomGrid's agents for this org: `A` — the
org's own runtime (Claude Code on the customer's machine, their tokens); `B` — VyomGrid-hosted
(the default; light model passes on Fireworks, ADR 0069); `A-prime` — a hybrid, set only from
Settings. ADR 0140 §1 placed it in the "AI proposal / question" field family — asked by the
interview like `cloud_provider`. That was wrong: unlike `cloud_provider` (a fact about the
*customer's* infrastructure, unknowable to the platform without evidence or a question),
`deployment_model` is a fact about *how the platform reaches this org* — and the platform
already records that, per repository connection, as `execution_mode` (`local` — agent-cli runs
on the customer's machine; `hosted` — the GitHub App / hosted worker executes it,
`agent_monitoring/api/_app.py::api_start_github_install`). Asking a person to restate what the
platform already derived from their own connect choice produced three stacked defects:

1. **The question should never have existed.** The value is knowable at connect time.
2. **The "Other" free-text path cannot answer an enum-backed fact.** The admin's free text was
   written straight to `product_profile_answers` and then failed
   `_write_through_org_runtime_config`'s enum check with the raw list of internal codes.
3. **The raw `HTTPException` from write-through validation was never caught as a friendly
   error** — `api_answer_product_question` only converts a `ValueError` to a readable `422`;
   `_write_through_org_runtime_config` raises `HTTPException` directly, so the internal codes
   reached the screen verbatim.

Store-before-validate compounded this: `ingest_profile_answer` called
`db.upsert_profile_answer` (which commits) *before* write-through validation ran, so the failed
free-text answer persisted in `product_profile_answers` while the question stayed `open` — a
half-state. (Self-healing on the same `(profile, field_key)` upsert key: a later correct answer
overwrites it.)

## Decision

### 1. `deployment_model` moves to the connect-flow-written family

In `product_ontology.v3.json`, `deployment_model` gets `"asked": false` — the same mechanism
`repo_access_model` already uses (`agent_core/ontology/loader.py::Field.asked`,
`onboarding_interview.py`'s `askable_fields` filter). It stays `required: true` and
`writes_through_to: org_runtime_config` — a required fact that is never asked, filled instead by
the connect flow below. `agent_core/prompts/onboarding_interview/skills/cloud.md` and
`agent_core/prompts/onboarding_interview/system.md`'s "must-know facts" framing drop
`deployment_model` from what the AI is told it may ask about; `cloud_provider` (still a genuine
unknown about the customer's infrastructure) stays asked.

### 2. The derivation: a `local` repo connection sets `A`, once, non-destructively

`POST /api/orgs/{org_id}/repos` (`api_create_repo`) — the seam that already carries an explicit,
admin-made connect-flow choice (`execution_mode`, defaulting to `local` per ADR 0070) — writes
`deployment_model="A"` through the existing validated `_write_through_org_runtime_config` path
when the new connection's `execution_mode` is `"local"` **and** the org's current
`deployment_model` is unset or still the default `"B"`. An org already at `"A"` or at the
explicit `"A-prime"` override (Settings only) is left untouched — the derivation never downgrades
an existing state and never overrides a person's explicit choice. A `hosted`-only org keeps the
default `"B"`.

This is a one-way, best-effort default, not a live sync: adding a `hosted` connection later does
not flip an org back to `"B"`, and an admin can always override in Settings
(`RuntimeConfigSection.tsx`, already builds `PUT /api/orgs/{id}/runtime-config`). Nothing here
prevents a future connect surface (e.g. the first `agent-cli report-run`) from being added as a
second, equally one-way source for the same derivation — this ADR only closes the one connect
flow already in front of us today.

### 3. Labels at the surface, codes at rest — a general rule, not a per-screen fix

Every enum-backed fact the interview *does* still ask (only `cloud_provider` today) keeps writing
literal `enum_values` into `product_questions.options_json` — codes are what's stored. What was
missing is the display step ADR 0140 §1 assumed already existed: `QuestionCard`
(`Product.tsx`) renders each option through the platform's own `optionLabel()` helper
(`copy.ts`, already built for `RuntimeConfigSection.tsx`) using the question's `fact_key`, so a
person never reads a raw code. This is the general form of the rule the removed
`deployment_model` question no longer needs, but the next enum-backed question will.

### 4. Free text on a remaining enum-backed question translates or stays open — never stores raw

A `fact_key` question whose field is `enum`-typed and answered via "Other" is normalized against
that field's `enum_values` and `option_labels` (case-insensitive substring match) before it is
written anywhere. A field whose `enum_values` includes `"other"` (every one left in the interview
today) always has somewhere to land; a future enum-backed question with no `"other"` member
leaves the question `open` and returns a human-readable `422` ("doesn't match one of the
options... — pick one of them") instead of the raw allowed-values list. This closes off the
`HTTPException`-bypasses-friendly-error path for good, not just for `deployment_model`.

### 5. Validate before store

`ingest_profile_answer` now runs write-through validation (including the §4 normalization)
**before** calling `db.upsert_profile_answer`. A rejected answer is never written to
`product_profile_answers` — no half-state, no upsert to self-heal from on the next answer.

## Consequences

- No migration. `product_ontology.v3.json` is a content-only change (an `Ontology`'s version
  field doesn't move — `asked` is metadata about *how* a fact is filled, not what shape the
  stored value has, so no prior profile's stored `ontology_version` is invalidated).
- One data cleanup, not a migration: any org whose `product_profile_answers` row for
  `deployment_model` holds free text left over from the bug is overwritten the next time this
  ADR's connect-flow derivation runs for that org (same upsert key), or can be corrected once by
  hand in `org_runtime_config` if the org has no `local` connection to trigger it.
- `docs/constitution/product/map/04-data-contracts.md` and `05-surface-map.md` gain the
  derived-at-connect note for `deployment_model`.

## Rejected

- **Ask `deployment_model` but only offer the two/three real options with no free text.** Still
  asks a person to state a fact the platform already has from their own connect choice — the
  root defect (§1) is the asking, not the option list.
- **Derive from the first `agent-cli report-run`.** A truer signal of *actual* local execution,
  but it requires the org to have already run a native skill once, leaving Mode A undetermined
  (defaulting to `B`, i.e. hosted-billed) for the entire window between connecting a repo and
  first running an agent locally. Left as a possible second source (§2) rather than blocking this
  fix on it.
- **Full LLM match for free-text-to-enum translation.** A deterministic case-insensitive
  substring match against `enum_values` + `option_labels` handles every enum-backed question the
  interview still asks (all of which fall back to `"other"` regardless); an LLM call is heavier
  machinery than the one remaining case needs. Revisit if a future enum-backed question with no
  `"other"` member needs subtler matching.
