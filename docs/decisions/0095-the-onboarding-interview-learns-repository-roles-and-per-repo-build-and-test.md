# 0095. The onboarding interview learns repository roles and per-repo build/test — ontology v2

**Status:** Accepted
**Date:** 2026-09-05
**Amends:** [ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
(one product profile per org — unchanged; this adds what the profile asks) and
[ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) §1
(the ontology is an authored artifact — this authors version **2** of it).
**Builds on:** [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(the product is the scope, and it may span repos),
[ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) (the
import that populates the roster).
**Scopes:** unit **D8**; spec [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md)
`tasks/02`. **Consumed by unit D9** (the repo profile) — D9 does **not** re-decide any of this.

## Context

The brain's target case is **an existing PoC going to MVP or production: several repositories,
connected at once**, not "repo two joins later." That import runs in an order — all backends, then the
database, then the frontend — and the 2026-09-05 session settled that **the order is a suggestion, not
a rule**: an upfront question asks how many repositories there are and which is backend / frontend /
database / other, and the order is *derived from those answers*. The stated intent was explicit that
this is **extra fields on the built onboarding interview, not new machinery.**

Separately, the repo-document lane (unit D9) settled that **build and test commands are asked per
repository, not per product.** Today they are not: `product_ontology.v1.json` has product-level
`build_command`, `test_command`, `package_manager` and `primary_language`, and
`product_profile_answers` stores exactly one row per `field_key`. A four-repo product has one build
command.

Three shapes were considered against the built code:

1. **A structured per-repo record** — one field whose value is a list of objects.
2. **Dynamic per-repo field keys** (`repo:<url>:build_command`). Rejected on evidence:
   `agent_core/ontology/loader.py::compute_completeness` is a pure function over the schema's
   **static** `required_fields()`; dynamic keys cannot be required, cannot be counted, and cannot be
   reported as missing.
3. **A nullable `product_profile_answers.repo_connection_id`.** Rejected on evidence: the repo-role
   question is asked **before** any connection exists — it is what determines the order connections are
   *made in*. There is nothing to key to at question time.

## Decision

### 1. Ontology **v2** adds a `record_list` field type

`agent_core/ontology/product_ontology.v2.json` is authored; `_ALLOWED_TYPES` in the loader gains
`record_list`, a list of objects with a declared item schema. The loader's fail-loud validation
(duplicate keys, missing `question`, missing `consumed_by`) extends over the item fields.
`_artifact_path` already resolves `product_ontology.v{N}.json`, and `product_profiles.ontology_version`
already pins a profile to a version — **the versioning machinery exists and is not changed.**

### 2. One new field, `repositories`, carries the roster question

`repositories` is a `record_list`, `required: true`, in the `repositories_and_access` category. Each
item:

| Item field | Type | Notes |
|---|---|---|
| `url` | string | the natural key — connections resolve to items by URL |
| `role` | enum | `backend｜frontend｜database｜other` — **exactly these four**, as decided |
| `build_command` | string | what builds *this* repository from a clean checkout |
| `test_command` | string | what runs *this* repository's tests |

**The import order is derived from `role`** — backends, then database, then frontend, then other — and
is presented to the human as a **suggested order they may reorder**, with the order actually used
recorded. It is never hard-coded and never enforced.

### 3. The v1 product-level fields stay, demoted to monorepo shorthand

`build_command`, `test_command`, `package_manager` and `primary_language` remain in v2 but become
**`required: false`**, documented as the answer for a product where `monorepo_or_polyrepo ==
"monorepo"` — one repository, one answer, no repetition.

**Where both are answered, the per-repo record is authoritative.** A consumer reads
`repositories[i].build_command` and falls back to the product-level field only when the item's is
absent. The fallback direction is stated once, here, so no consumer invents its own.

Existing v1 answer rows keep their meaning and their keys. **There is no answer-store migration** —
`product_profile_answers` is untouched, and a v1-pinned profile keeps behaving exactly as it does
today.

### 4. What this does *not* do

- **It does not create a repo entity in the profile.** `repositories` is an *answer*, not a table;
  `repo_connections` stays the authoritative record of a connection, per
  [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
  §4's write-through rule. The answer records that the question was asked and answered.
- **It does not add a second product-profile grain.** ADR 0077's one-profile-per-org is unchanged.
- **It does not decide anything about the repo profile document.** Where per-repo build/test is
  *rendered*, what file it lands in, and how its staleness is checked are unit D9's. D9 **consumes**
  this field and must not re-open its shape.

## Rejected alternatives

- **Dynamic per-repo field keys.** Rejected — breaks `compute_completeness`'s static required-field
  model, which [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
  VD7 requires to be pure, deterministic and never model-reported.
- **`product_profile_answers.repo_connection_id`.** Rejected — connections do not exist when the
  question is asked; the answer is what decides the order they are created in. It also costs a
  migration to a table this decision otherwise leaves alone.
- **Retire the v1 product-level build/test fields entirely.** Rejected: a single-repo customer would
  answer a one-item list to say what one field says, and existing answered rows would become orphaned
  keys.
- **Keep the product-level fields required and make per-repo an override.** Rejected: D9's repo
  profile would then have two possible sources per repository and would have to encode a fallback rule
  of its own — the redundancy the repo-document decision identified as the measured harm.
- **More role values** (`mobile`, `data-pipeline`, `infra`, `docs`). Rejected as scope creep against a
  decision already taken: four values, `other` absorbs the rest, and evidence from a real customer is
  what would justify a fifth.
- **Deriving the roles instead of asking.** Rejected — the roles determine an import order whose
  conflicts stop the import for a human anyway
  ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1), so
  asking is cheaper than guessing and then asking.

## Consequences

- **`product_ontology.v2.json` is authored**, `_ALLOWED_TYPES` gains `record_list`, and the loader
  validates item schemas. `product_ontology.v1.json` **stays on disk** — profiles pinned to v1 must
  keep loading.
- **New profiles pin `ontology_version = 2`.** Existing profiles stay on v1 and answer the v1 schema
  until something re-pins them; no backfill, no forced re-interview.
- **`compute_completeness` learns one rule:** a `record_list` is answered when it has ≥1 item and
  every item's required item-fields are answered. It stays pure and deterministic.
- **The onboarding interview's question count grows by one** (a repeated one). This is the friction
  ADR 0071's LLM-run interview exists to absorb.
- **Unit D9 inherits a decided input.** Per-repo build/test has one home and one authority direction;
  D9 renders it and does not re-derive it.
- **`docs/help/onboarding.md` gains the multi-repo sequence** — list every repository and its role
  first, then connect them in the derived order.
