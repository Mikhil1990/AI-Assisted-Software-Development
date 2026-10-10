# 0249. The request-opening call is two parallel calls, and a long model call gets a read timeout that fits its output

**Status:** Accepted — code built 2026-10-03, live check pending
**Date:** 2026-10-03
**Stream:** `agent-context`
**Request:** [10-dossier-flow-fixes-after-sms-request](../constitution/requests/10-dossier-flow-fixes-after-sms-request/request.md)
**Builds on:** [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) (the `LLMClient` protocol does not change), [ADR 0117](0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md) (static prefix first), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) (thinking counts against `max_tokens`), [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (split, never cut).
**Amended by:** [ADR 0260](0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md) §1–§3 (a Fireworks call streams; the read timeout becomes an idle limit by effort under this ADR's total wait, which is unchanged).
**Supersedes in part:** [ADR 0194](0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) §2 ("drafted in the persona pass's own call" → its own parallel call); [ADR 0217](0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §1/§2 ("the same reply" → call A).

## Problem
When a person opened a request, the app showed "suggestion failed: … Read timed out (read timeout=90) — ratify by hand". One high-effort call wrote nine parts. The client waited a fixed 90 seconds and retried a timeout three times. One timeout lost every part: no sign-off list, no brief, no conditions, no stage path.

## Decision
1. **Read timeout fits the output.** `UnifiedLLMClient` waits `(10, max(90, max_tokens / 50))` seconds: 50 tokens per second is a slow floor for the whole output, thinking included. 32,000 → 640 s. 4,000 → 90 s. No new config field.
2. **A read timeout is retried once.** The model already had its full time. Connection errors, 429 and 5xx keep `max_retries`. Two parallel calls × 2 tries × 640 s ≈ 21 min stays under the 1,800 s job limit.
3. **The open call is two calls, run at the same time.** Call A "who and which path": `required_personas`, `over_inclusive`, `over_inclusive_note`, `constraints`, `ux_intent`, `stage_path`, `suggested_kind`, `suggested_kind_reason`. Call B "the brief": `brief` and `terms`. Constraints stay in A so a request never gets a security condition with no security reviewer. One shared system text is the static prefix, the documents follow, the part's JSON shape and rules come last. Each rule sits in the call it governs, unchanged.
4. **Each call fails on its own.** A fails → `suggestion_error`, `constraints_error`, `ux_intent_error`, `stage_path_error`, `kind_suggestion_error`. B fails → `brief_error`, `terms_error`. The other call's parts still land. The return shape and the stored fields are unchanged. One client is shared: nothing on this path reads `last_usage`.

## Rejected
Streaming (changes all three provider paths). Lower effort or `max_tokens` (ADR 0244 §7). A per-agent timeout knob (the value never differs from the formula).

## Consequences
No migration, no SPA change. Every agent with `max_tokens` above 4,500 now waits longer before it fails. The "suggestion failed" line appears only when call A fails. Cost: the shared prefix is read twice (the second call can hit the cache). A real model's time per call is not measured here.
