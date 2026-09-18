# 0167. A field the owner marked "I don't know" gets a cited proposal from the mirrored docs, on the understanding run

**Status:** Accepted
**Date:** 2026-09-18
**Unit:** U6 (catalogued in [unit-catalog.md](../roadmap/unit-catalog.md)) · stream `agent-context`
**Extends:** [ADR 0158](0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
(the corpus this reads), [ADR 0155](0155-critical-vs-good-to-have-product-questions-and-free-text-clarification.md)
(propose, never write; critical vs good-to-have), [ADR 0157](0157-an-auto-proposal-never-overwrites-a-confirmed-answer-and-a-proposal-is-confirmable-in-the-ui.md)
(the store guard this must not trip). Supersedes nothing.
**Builds on:** [ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)
("I don't know" is `answered` with no option or text, §2/VD8; questions carry `evidence` and options),
[ADR 0159](0159-a-block-is-a-ticked-part-at-folder-grain-and-understand-product-writes-the-roster.md)
§2/§4 (an unattended DB-side step inside `run_understanding`: never halts, human edit wins,
idempotent), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
§2 (an unchanged input must not churn output), [ADR 0161](0161-document-selection-order-is-a-fixed-rule-not-a-model-ranking.md)
(the corpus selection is a fixed rule).

## Context

Production `personalAgent` (verified 2026-09-18, `agent-cli proddb`) holds `primary_language`,
`notification_channel` and `alerting_channel` as `"__unknown__"`, while the repository's own mirrored
documents state the answers (`docs/01-seed-app.md`: Kotlin Android client, Python + FastAPI backend;
`deploy/f14-cloud-run.sh`: GCP Cloud Run). Understanding ran successfully eight times.

**The capability to read the corpus and propose already exists; it is not reachable for these
fields.** `run_understanding` runs `run_cross_repo_pass`, whose loop (`onboarding_interview._run_loop`)
reads the ADR 0158 corpus and stores LLM proposals as `produced_by='auto'`. But it only offers a
field the model has not been told is answered: `remaining = askable − existing_answers`, and
`existing_answers` is built from **every** `product_profile_answers` row, a person's "I don't know"
included. An IDK'd field therefore never reaches the model again, however good the documents are. The
owner said "I don't know" when the corpus held nothing (ADR 0158's own Context: the interview asked
what the mirror already answered); the corpus has since been fixed and the answer is frozen behind it.

**Writing the proposal the obvious way makes things worse.** A `produced_by='auto'` write over an
IDK row is a no-op by ADR 0157 §1 (the store never lets `auto` overwrite a non-`auto` row). Amending
that guard would let the write land — and `compute_completeness` skips every `auto` row, so the field
would leave `answered_keys` and return to `missing_required`. A person who had resolved a field would
find step 3 blocked again by a machine's guess, until they confirmed it.

Never-answered fields are not the gap: the existing pass proposes them on the next run against an
image carrying ADR 0158. So the unit is narrow: **fields a person resolved as "I don't know".**

## Decision

**Simplified 2026-09-18 (same day, before any commit): the first draft of this ADR specified a new
module, a second model call, a prompt directory and a digest rule. The user asked whether it was not a
small change; on re-reading the code it is. This is the decision as it stands.**

### 1. Stop hiding "I don't know" fields from the existing pass — for `cross_repo` and `new_repo` only

In `cli/onboard.py::run_understanding`, for the `cross_repo` and `new_repo` moments, `existing_answers`
is built **without** the rows whose value is `UNKNOWN_ANSWER`. Those fields fall into the pass's
`remaining` set and are offered to the model again, with the docs it already reads (ADR 0158). The
`repo` moment is unchanged (it has no whole-corpus view). Nothing else in `_run_loop`, the prompts or
`detect_answers` changes. No new module, prompt, agent key or config entry: it rides the model call
that already happens.

### 2. A proposal for an "I don't know" field is stored as an open question, not an `auto` row

`_store` splits the pass's proposals. A proposal for a field that is **currently "I don't know"** is
not passed to `ingest_profile_answer` (the store would silently drop an `auto` write over a human row,
ADR 0157 §1, and loosening that guard would re-block step 3 because `compute_completeness` skips
`auto` rows). It becomes one open `product_questions` row: `fact_key`, `options_json=[value]`,
`evidence` as the model gave it, `moment`, `prompt_version` = the interview prompt's. Every other
proposal takes the existing `auto` path, untouched. Confirm is the existing `answer_product_question`
(a human write; enum normalisation, the "other" warning and the admin write-through gate all apply).
Completeness is untouched until a person answers.

### 3. Which proposals are kept

Only those that pass three cheap checks, else dropped with a debug log: the value is a non-empty
string and, for an enum field, one of `enum_values` and not `"other"`; the field is not `parts` or
`secret_ref`; and the proposal's `evidence` **names a document path from the corpus the model was
shown**. The last check is a substring test, weaker than quoting a passage but enough to stop a
citation of a file that does not exist. A field with an open question already gets no new one.

### 4. No thrash: one question per (field, value)

The question text is deterministic — built from the field's own label and the proposed value — and a
proposal is skipped if a question with that text exists in **any** status. A dismissed or answered
card for that value does not return; a different value (docs changed) may produce a new card.
Accepted limit, stated: this is text equality, so it holds because the text is templated, not
model-worded.

### 5. Failure posture

The conversion in §2 is wrapped so an exception in it is logged and skipped — the run's existing
proposals still store. Empty corpus or no "I don't know" field means nothing changes; the pass is
otherwise exactly today's.

### 6. The manifest-detection fix is not part of this unit

Widening `detect_answers` (one folder deep, `build.gradle` → Kotlin) is a separate small fix, decided
with the user 2026-09-18. It only helps fields with no answer yet, so it could not repair
`personalAgent`. Owed chore in the catalog.

## Consequences

- For `personalAgent`, the next `understand-product` on an image carrying ADR 0158 turns each
  "I don't know" field the docs answer into one card citing the file; a click writes the answer.
- No migration, route, table or SPA change expected (Mode B confirms the one-option card renders).
- `existing_answers` for two moments no longer includes "I don't know" rows, so the interview prompts
  will re-offer those fields on every cross-repo run. If the docs still say nothing, the model
  proposes nothing and no card appears; the cost is those fields in the prompt, not a new call.
- A person's "I don't know" is honoured (never overwritten) but no longer permanently hides a field
  the docs can answer.

## Alternatives rejected

- **A separate new pass/module with its own call, prompt and digest rule** (this ADR's first draft).
  More code and a second model call for what the existing pass can do once it is allowed to see the field.
- **Store the proposal as an `auto` row.** Dropped by ADR 0157's guard; if the guard is loosened, it
  re-blocks step 3.
- **Amend ADR 0157 §1 so `auto` may overwrite "I don't know".** Same re-block.
- **A new suggestions table or column.** `product_questions` already has the shape.
- **An on-demand button.** The flow is "understanding runs, suggestions appear".
- **A verbatim-quote check.** Needs a new output field and prompt change; the path check is the
  smallest guard that stops invented files. Revisit if invented paths turn out to be a real failure.
