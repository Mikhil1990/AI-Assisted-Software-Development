# Spec Plan: Corpus fact proposals — a field the owner marked "I don't know" gets a cited suggestion

**Status:** `decisions-closed` · 2026-09-18 · unit U6 · decisions closed 2026-09-18; ready to schedule · one session, tasks 01 → 02, no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U6 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context`
**Depends on:** [ADR 0158](../../../../decisions/0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
and [0159](../../../../decisions/0159-a-block-is-a-ticked-part-at-folder-grain-and-understand-product-writes-the-roster.md)
(both built 2026-09-18; the acceptance run needs an image that carries them).
**Governing ADR:** [0167](../../../../decisions/0167-a-field-the-owner-marked-i-dont-know-gets-a-cited-proposal-from-the-mirrored-docs-on-the-understanding-run.md)
(read in full before any task). Also binding: [0155](../../../../decisions/0155-critical-vs-good-to-have-product-questions-and-free-text-clarification.md),
[0157](../../../../decisions/0157-an-auto-proposal-never-overwrites-a-confirmed-answer-and-a-proposal-is-confirmable-in-the-ui.md),
[0140](../../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) §2/VD8.

---

## Why this spec exists

Production `personalAgent` holds `primary_language`, `notification_channel` and `alerting_channel` as
`"__unknown__"` although its mirrored docs state them. The corpus-reading proposal loop already exists
(`run_cross_repo_pass`), but it is never shown a field that has any stored answer — a person's "I don't
know" included — so an IDK'd field stays frozen even after ADR 0158 fixed the corpus. Writing an `auto`
row over the IDK is blocked by ADR 0157's guard and, if allowed, would re-block step 3. So the fix is a
small **extra** step at the end of `understand-product`: propose from the docs as an open question card
that cites the file, and let the person confirm or ignore it. **Nothing fills without a person.**

**Evidence (verified 2026-09-18, `docs/status/deployment.md` final entries):** 8 successful
`understand-product` runs; `doc_mirror_files` 6 rows / 54,803 chars; the two IDK'd questions
(`primary_language`, `notification_channel`) are `answered` with `answer_option`/`answer_text` NULL —
**by design** (ADR 0140 VD8), not data loss. The reference checkout is
`/home/mikhil-shetty/Desktop/sdlcEngineering/personalAgent` (commit `2dd7535`).

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| 1 | ~~Trigger: automatic in `run_understanding` or an on-demand button~~ | closed — VD1 |
| 2 | ~~Proposal representation: `auto` row, a question row, or both~~ | closed — VD2 |
| 3 | ~~Eligibility: which fields, critical vs good-to-have, top-level vs per-part~~ | closed — VD3 |
| 4 | ~~Evidence and prompt versioning; input gate~~ | closed — VD4, VD5 |
| 5 | ~~UI surface, confirm click, no-thrash rule~~ | closed — VD2, VD5 |
| 6 | ~~Determinism tier: does `detect_answers` widening share this unit~~ | closed — VD6 (user, 2026-09-18: separate) |
| 7 | ~~Failure posture~~ | closed — VD7 |

**No open rows.**

## Verified Decisions

Simplified 2026-09-18 after the user asked whether it was not a small change — see ADR 0167 §Decision.

| # | Decision |
|---|---|
| **VD1** | **Un-hide "I don't know" fields.** In `run_understanding`, for `cross_repo` and `new_repo` only, `existing_answers` is built without rows whose value is `UNKNOWN_ANSWER`, so the existing interview pass offers those fields to the model again. `repo` moment unchanged. No new module, prompt, agent key or config. (§1) |
| **VD2** | **Store a proposal for an "I don't know" field as an open `product_questions` row**, never an `auto` row: `fact_key`, `options_json=[value]`, `evidence` as given, `moment`, `prompt_version` = the interview prompt's. Every other proposal takes the existing `auto` path untouched. Confirm = existing `answer_product_question`. (§2) |
| **VD3** | **Keep a proposal only if:** value is a non-empty string (enum: ∈ `enum_values`, not `"other"`); field is not `parts`/`secret_ref`; `evidence` names a document path from the corpus shown to the model; no question for that field is open. Otherwise drop with a debug log. (§3) |
| **VD4** | **No thrash:** the question text is templated from the field label and value; skip if a question with that text exists in any status. A different value may produce a new card. Limit accepted: text equality. (§4) |
| **VD5** | **Failure posture:** the conversion is wrapped — an exception is logged and skipped, the run's other proposals still store. No "I don't know" field or empty corpus → behaviour identical to today. (§5) |
| **VD6** | **Out of scope:** widening `detect_answers`; owed chore in the catalog. (§6) |

## Out of scope — stop and say so if a diff reaches these

- `detect_answers`, `_auto_detect_proposals`, `_run_loop`, the interview prompts, the ontology.
- `compute_completeness`, `upsert_profile_answer` (either backend), `ingest_profile_answer`, `answer_product_question`.
- `derive_product_sections_from_inputs` and every baseline `input_digest`.
- The `repo` moment, any migration, route, table or `agent_monitoring/` change.

## Review Notes — the regressions a naive reading passes

1. **No `auto` write for an "I don't know" field.** It would be silently dropped by ADR 0157's guard; the proposal must become a question row instead.
2. **Only the `cross_repo` and `new_repo` moments change.** The `repo` branch still passes every answer, "I don't know" included.
3. **Fields with a real or `auto` value are untouched** — only `UNKNOWN_ANSWER` rows leave `existing_answers`.
4. **A dismissed card must not return** for the same value, and a field must not get a second open card.
5. **The §01/03/12/11 `input_digest` must not move** (open questions are not clarifications).
6. **A non-admin confirming a `writes_through_to` field is still refused** — the existing `PermissionError`, unchanged.
7. **Both backends** — only `monitoring_db` functions (`create_product_questions`, `list_product_questions`, `get_profile_answers`).
8. **The tree has uncommitted prompt-pack edits** (`agent_core/prompts/onboarding_interview/*`, `onboarding_interview.py`, `cli/onboard.py`). This unit edits `cli/onboard.py`: commit them first or list them in the session's diff baseline.

## Start here

**One grouped session: tasks/01 → tasks/02** (the spec names the group; no migration, so the one-migration limit holds).
Each task's Evaluation Criteria are verified in full before the next starts. **Tests:** K7 — add none
unless the user asks; run the existing suite and verify with a scratch fake-LLM script in the session
scratchpad.

| Step | Task file | Stream | Touches |
|---|---|---|---|
| 1 | [tasks/01 — un-hide "I don't know" fields and store their proposals as cards](tasks/01-unhide-idk-fields-and-store-cards.md) | `agent-context` | `agent_core/cli/onboard.py` only (`run_understanding` + `_store`) |
| 2 | [tasks/02 — see it on the Product page, prove it, close](tasks/02-see-it-and-close.md) | `frontend-ux` | SPA only if the one-option card fails; `docs/status/`, `map/`, spec Status |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. Last recorded: **673 passed, 12 skipped** (`docs/status/deployment.md`, 2026-09-18); if yours
differs, say so before starting.
