# 0148. Every asked enum field offers `other`, and free-text matching is whole-word

**Status:** Accepted
**Superseded in part by:** [ADR 0150](0150-a-typed-other-answer-is-matched-to-an-option-by-one-small-llm-call.md) (2026-09-17) — §3: matching is one small LLM call; `aliases` removed. §1, §2, §4 stand.
**Date:** 2026-09-17
**Amended (2026-09-17, same day):** an answer that lands on `"other"` is saved **and returns a `warning`** the person sees at answer time — the connector message only for `cloud_provider` (the one asked enum whose stored value selects a connector; `"other"` there routes like `none` in `org_runtime_config` instead of the `422` §1 left in place), and "nothing reads this answer yet" for every other enum. Verified: nothing reads the profile's `observability_provider`, so it is info-only, not connector-backed.
**Amends:** [ADR 0147](0147-deployment-model-is-derived-from-a-local-connect-flow-never-asked.md)
§4 — its parenthetical claim that every enum field left in the interview has an `"other"`
member ("every one left in the interview today") was **false**, and the §4 normalization's
raw-substring match could silently store a wrong value.
**Raised by:** a user review on 2026-09-17: a typed answer to the interview's
`observability_provider` question was rejected with a 422 after the admin had already
typed it — the exact defect ADR 0147 §4 claimed to have closed for good.

## Context

ADR 0147 §4 built the right mechanism — normalize a free-text ("Other") answer against
the field's `enum_values` + `option_labels`, fall back to `"other"` — and asserted as
true the premise it depended on: *"A field whose `enum_values` includes `"other"` (every
one left in the interview today) always has somewhere to land."* Nobody checked that
against the question list. Three of the enum fields still being asked had no `"other"`
member, so for them any typed answer that matched no option was rejected with the
friendly-but-final 422: `observability_provider`, `ticketing_system`,
`notification_channel` (`cloud_provider` and `parts.role` did have one). The interview's
system prompt made the same claim from the other side — "the platform adds ['Other']
automatically to every question it stores" — which is true of the UI
(`QuestionCard` renders an Other radio with a free-text input on every question) but not
of storage for those three fields: the text the UI collected had nowhere to land.

The review also surfaced a second, quieter defect in the §4 normalization itself: it
matched enum codes as raw substrings, and `deployment_model`'s codes are single letters —
`"a"` is a substring of almost any English sentence, so a typed "Other" answer to
*anything* ("in our infrastructure which is gcp cloud") normalized to `deployment_model="A"`
and wrote through. The 422 that prompted ADR 0147 would, after ADR 0147, have become a
silently wrong stored value instead.

## Decision

### 1. Every enum field the interview can ask carries an `"other"` member

`product_ontology.v3.json` gains `"other"` in `enum_values` for `observability_provider`,
`ticketing_system`, and `notification_channel` (`cloud_provider` and `parts.role` already
had it). A content-only change — no migration, same reasoning as ADR 0147's
Consequences. The connect-flow-written fields (`deployment_model`, `repo_access_model`,
`cloud_secret_binding`, `github_installation_id`, `ado_organization`, `ado_project`) are
exempt: they are `asked: false`, so no typed answer can ever reach them, and their
friendly-422 rejection stands as the correct behavior.

### 2. The guard is a test, not a claim

`tests/agent_core/test_product_ontology.py` fails if any asked enum field in v3 (item
fields included; `produced_by` exempt as per-part provenance metadata, never a question
option) lacks an `"other"` member. ADR 0147 §4's premise is now enforced, not asserted.

### 3. Free-text matching is whole-word, with an authored alias vocabulary

`_normalize_enum_free_text` matches terms as whole words (non-word-character-flanked,
case-insensitive) and never matches a term shorter than 2 characters — a single-letter
code can no longer absorb a sentence. Because codes and labels alone cannot translate
real product vocabulary ("Cloud Logging" is Google's logger, but no substring of
`gcp_error_reporting` says so), `Field` gains an **`aliases`** attribute: a
`{enum value: [lowercase terms]}` map the loader validates is a subset of
`enum_values`, authored in the ontology next to `option_labels` — the vocabulary's home
is the artifact, not the API layer. v3 carries aliases for `observability_provider`
("cloud logging", "google cloud", "stackdriver", "aws", "azure", "application insights",
…), `ticketing_system` ("azure devops", "ado", "github"), and `notification_channel`
("in app", "in-app"). Still deterministic, no LLM — ADR 0147 §Rejected's reasoning holds;
aliases are cheap authored data, not heavier machinery.

### 4. Consumers tolerate `"other"`

Verified, not assumed: `observability_provider="other"` reaching
`query_observability` raises `ValueError` for an unknown provider, which
`incident_learning.py` already catches as a blind spot (ADR 0124 §3) — never an
exception. `ticketing_system` and `notification_channel` have no runtime reader today
(`consumed_by` names intent, not wiring), so `"other"` cannot break what doesn't read it.
The interview prompt (`system.md`, prompt_version 2 → 3; the three skill files → 2)
now says explicitly: never list the literal `"other"` member in your options, even though
it is one of the `enum_values` — the platform's own Other path carries it, and a listed
`"other"` would double-render.

## Consequences

- A typed "Other" answer to **every** question the interview still asks now stores or
  normalizes — none can 422 for lack of a landing spot.
- `docs/constitution/product/map/04-data-contracts.md` § *product profiles* gains the
  `aliases` attribute and the `"other"` guarantee.
- The alias lists are prose-adjacent data and can drift from how people actually talk;
  they are cheap to extend (one JSON list) and the `"other"` fallback bounds the damage
  of a miss — a miss lands in `"other"`, never an error.
- `product_ontology.v1.json`/`v2.json` stay on disk unchanged (all profiles are v3 since
  migration `0055`; the guard test pins v3 only).

## Rejected

- **Fix the three fields only and skip the guard test.** The exact failure being fixed
  is "a claim nobody checked against the question list"; without the guard, the next
  enum-backed field ships and the same 422 returns.
- **Drop the enum layer and store free text verbatim.** The must-know facts are
  machine-consumed — `query_observability(provider)` dispatches on the code,
  `org_runtime_config` routes execution on `deployment_model` — so the value at rest must
  be a code. The interview is AI-led and free-flowing everywhere else; determinism lives
  only at this storage boundary (ADR 0147 §3's codes-at-rest rule).
- **An LLM match for free-text translation.** Still unnecessary: whole-word matching over
  authored aliases handles the real vocabulary, and the `"other"` fallback bounds every
  miss to a legitimate answer instead of an error.
