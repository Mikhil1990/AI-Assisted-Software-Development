# 0155. Critical vs. good-to-have product questions, and free-text clarification

**Status:** Accepted
**Date:** 2026-09-18
**Raised by:** a user review of the Product wizard's "Answer our questions" step: an
"I don't know" answer (`UNKNOWN_ANSWER`, unit D6) or a dismissed question left the step
permanently `blocked`-in-spirit even after the person had explicitly resolved it, because
`compute_completeness` (`agent_core/ontology/loader.py`) treated both as unanswered
forever. The user decided this is only right for a field that actually wires a live
integration or writes through to `org_runtime_config` — everything else should never
block, and even a field that does matter should only warn, never gate.

## Context

`compute_completeness` had one binary per required field: answered or not, with
`UNKNOWN_ANSWER` and (for a fact-bound question) dismiss both landing on "not" — forever,
since neither state could ever change to "answered" without a real value. There was no
way to say a field mattered more than another; `required`, `writes_through_to` and
`consumed_by` (free text) don't cleanly separate "blocks a real feature" from "cosmetic".

## Decision

1. **A new `critical: bool` flag** on an ontology `Field` (`agent_core/ontology/loader.py`,
   `product_ontology.v3.json`), defaulting `false`. Set `true` on the 11 fields that feed a
   live integration or `org_runtime_config` (a real consumer, never a cosmetic one):
   `cloud_provider`, `cloud_secret_binding`, `github_installation_id`, `ado_organization`,
   `ado_project`, `observability_provider`, `ticketing_system`, `slack_workspace`,
   `notification_channel`, `confluence_space`, `notion_workspace`. Every other field
   (including `alerting_channel`, deliberately left out — its own provider field already
   covers the same warning) is "good to have".
2. **`UNKNOWN_ANSWER` (and, per Decision 3, a dismissed fact) now always counts as
   answered** in `compute_completeness` — it never lands in `missing_required`, for any
   field, critical or not. This unblocks the "Answer our questions" step and eventually
   sign-off once every question is answered-or-dismissed, regardless of criticality.
3. **A critical field resolved this way is reported in a new `unresolved_critical`** key
   on `compute_completeness`'s return dict — a non-blocking warning signal, never a
   completeness gate. A good-to-have field resolved the same way produces no signal
   anywhere (fully green). No `record_list` field is critical today, so a `record_list`
   item's own "I don't know" handling (still `missing`, per-item) is unchanged — out of
   scope for this decision.
4. **Dismissing a fact-bound `product_questions` row now also posts `unknown=True`
   through `ingest_profile_answer`** for that field
   (`agent_monitoring/api/_helpers.py::answer_product_question`), before resolving the
   question as `dismissed`. Previously dismiss never touched `product_profile_answers` at
   all, so the field had no answer row for `compute_completeness` to read — it would have
   stayed in `missing_required` forever despite being resolved from the person's point of
   view. `compute_completeness` still reasons only about `product_profile_answers`; this
   keeps that the single source of truth rather than adding a second one keyed on question
   status.
5. **Yellow shows in three places**, all reading the same `unresolved_critical` list: a
   per-question marker (a small list of resolved-but-critical questions on the Product
   page, tooltip `"This affects {label} — it may not work as expected."`), a step badge on
   "Answer our questions" (`Stage.hasUnresolvedCritical`, the same shape as the existing
   `needsReSigning` flag — a "done, but…" caveat, not a fifth `StageState`), and a standing
   Product-page banner (`"Some features may not work as expected: {names}"`, visible
   whenever the list is non-empty, not only at the moment of dismissal).
6. **A new free-text clarification box** on that banner lets a person resolve a yellow
   item without re-opening the original question. One small class-C LLM call
   (`agent_core/critical_field_clarification.py`, agent key
   `critical_field_clarification`, model pinned to `glm-5p3-flash`, temperature 0 — same
   shape as ADR 0150's `enum_answer_match`, `ClarificationExtractionUnavailable` on any
   failure) reads the note plus the still-unresolved critical fields' labels/questions and
   proposes, for each field the note actually addresses, the plain-text value it gives.
   This is a deliberately **separate, narrower** seam from ADR 0150's matcher: it only
   attributes text to a field, never to an enum option. A new read-only route,
   `POST /api/orgs/{org_id}/products/{product_id}/profile/clarify-critical`, returns the
   proposals for the person to review; it never writes. On confirming, the accepted
   `{field_key, value}` pairs are posted through the **existing**
   `POST /api/profile/answers` (`ingest_profile_answer`), one call per field — so the
   typed/derived value becomes that field's real answer (not a side note), which already
   runs an enum value through ADR 0150's own matcher, and already enforces admin-only
   write-through to `org_runtime_config` unchanged.

## Consequences

- `ProfileCompleteness`'s wire shape gained a fourth key, `unresolved_critical:
  string[]`, alongside the existing three — every caller (the one API route, the SPA's
  `ProfileCompleteness` type, `answerWork`/`deriveUnderstandingStage`) reads it
  additively; nothing that only read `missing_required` needed to change.
- A dismissed fact-bound question now always writes a `product_profile_answers` row
  (`UNKNOWN_ANSWER`), where before it wrote none — a strictly additive change to that
  table's contents, not a schema change.
- One more small, cheap LLM call type in the codebase, run by the hosted server per ADR
  0149 — consistent with the existing `enum_answer_match`/`packet_shape_review` passes.
- `tests/agent_monitoring/test_product_profile.py::test_unknown_answer_state_leaves_field_in_missing_required`
  asserted the old contract and was rewritten
  (`test_unknown_answer_state_counts_as_answered_but_warns_when_critical`) to check both
  halves: a non-critical field is fully resolved, a critical one is resolved but still
  flagged.

## Rejected

- **A separate "clarification note" stored alongside the unresolved answer**, leaving the
  field itself still `UNKNOWN_ANSWER`. Rejected by the user: the typed/derived text should
  become the field's real answer, reusing the existing answer pipeline (and its enum
  normalization, write-through and admin gating) rather than inventing a second kind of
  "answered".
- **Auto-clearing a yellow item from the clarification note with no confirmation step.**
  Rejected by the user: the AI proposes, the person reviews and confirms before anything
  is written — the same shape as any other AI-derived proposal in this product (an
  `auto`-produced profile answer, ADR 0071 §2 Review Note 4).
