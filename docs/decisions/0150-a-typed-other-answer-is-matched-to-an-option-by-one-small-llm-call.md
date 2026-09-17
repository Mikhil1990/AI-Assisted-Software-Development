# 0150. A typed "Other" answer is matched to an option by one small LLM call

**Status:** Accepted
**Date:** 2026-09-17
**Supersedes in part:** [ADR 0148](0148-every-asked-enum-field-offers-other-and-free-text-matching-is-whole-word.md)
§3 (whole-word matching over an authored `aliases` vocabulary) and the matching half of
[ADR 0147](0147-deployment-model-is-derived-from-a-local-connect-flow-never-asked.md) §4 /
its *Rejected — An LLM match*. ADR 0148 §1, §2 and §4 (every asked enum field has
`"other"`, the guard test, consumers tolerate `"other"`) stand.
**Raised by:** a user review on 2026-09-17 of ADR 0148's matcher: broad alias words picked
the wrong option whenever an answer named two things — "Datadog on Azure" was stored as
`app_insights`, "Sentry, we are on AWS" as `cloudwatch`, "Linear, code is on GitHub" as
`github_issues`. The user decided the match need not be deterministic.

## Context

A word list cannot tell which of two names in a sentence is the answer; every fix
(ordering, more words, fewer words) trades one wrong pick for another. Reading a short
sentence and picking the option it means is exactly what a small model does well, and the
output is one code — a few tokens.

## Decision

1. **An answer that is exactly an option's code or label** (case-insensitive, whole
   string) is stored as that code with no model call — a picked option costs nothing.
2. **Anything else is one class-C LLM call** (`agent_core/enum_answer_match.py`, agent key
   `enum_answer_match`, model pinned in code to `glm-5p3-flash`, temperature 0, same shape
   as `packet_shape_review`): input is the question, the options (code + label) and the
   typed text; output is `{"value": "<code>"}` — one member of `enum_values`, or `"other"`
   when none fits. An off-list reply is treated as no match.
3. **No match stores `"other"`** and the answer comes back with ADR 0148's `warning`.
   **When the call cannot run** (no credentials, timeout, bad reply) the answer still lands
   on `"other"` with the same warning — a typed answer is never lost to a model outage.
4. A field with no `"other"` member (only `asked: false` fields) keeps the friendly
   `ValueError` → 422 when there is no match.
5. `Field.aliases` is removed from the loader and the v3 artifact — nothing reads it.

## Consequences

- One cheap model call per typed "Other" answer; none for picked options.
- The stored value is no longer reproducible bit-for-bit; the typed text is still kept on
  the question row (`answer_text`), so a wrong pick can be seen and re-answered.
- The hosted server makes this call — consistent with
  [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
  (the server does non-code work) and the existing hosted class-C passes.

## Rejected

- **Keep aliases and fix the ordering.** Moves the wrong pick around rather than removing it.
- **Refuse the answer when the model is unavailable.** Loses what the person typed; `"other"`
  plus the warning is the honest outcome.
