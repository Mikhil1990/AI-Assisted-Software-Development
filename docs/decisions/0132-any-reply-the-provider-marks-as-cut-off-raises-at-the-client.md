# 0132. Any reply the provider marks as cut off raises at the client

**Status:** Accepted
**Date:** 2026-09-15
**Unit:** U2 entry, third code-lane candidate follow-up ([unit-catalog.md](../roadmap/unit-catalog.md) § U2) · stream `frontend-ux`
**Amends:** [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §2–§3 — the guard no longer requires the cut-off reply to be empty. [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) holds: `LLMClient` gains no member.

## Context

ADR 0122 made `UnifiedLLMClient` raise `LLMEmptyContentError` when the provider marks a reply as cut
off (`finish_reason: length` / `stop_reason: max_tokens`) **and** the content is empty. A cut-off reply
that still carried text was returned as if it were complete.

On 2026-09-14 the hosted onboard of `Mikhil1990/personalAgent` spooled a section-12 baseline record
whose `text` was the model's raw reply, `{"prose": "| Term | …", "realized_by": [ …`, stopping mid-list.
The prompt asks for JSON; the reply was cut off; `baseline_deriver._parse_derived` failed to parse it
and, as designed, fell back to "the raw reply is the prose". That record only failed to reach the
database because the worker could not report at all. Once [ADR 0131](0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md)
stores it in-process, broken JSON becomes section 12 v1 as `observed`.

The same shape applies to every narrative consumer: a cut-off report reads as a complete one.

## Decision

1. **Any reply the provider marks as cut off raises.** New `LLMTruncatedReplyError(RuntimeError)`;
   `LLMEmptyContentError` is now its subclass, kept for the empty case, so the message still says
   "returned no content" where that is what happened. The check stays at the single shared guard
   (`_guard_truncated_empty`), so all three adapters (Fireworks, OpenAI, Anthropic) change together.
2. **Still narrow in the other direction** (ADR 0122 §3 unchanged): a reply that finished normally
   is returned as-is, empty or not. Only the provider's own cut-off signal raises.
3. **The hosted baseline deriver's ceiling rises to 12000** (`AGENT_LLM_MAX_TOKENS_BASELINE_DERIVER`
   in `deploy-dashboard.yml`), beside `REPO_PROFILE_DERIVER` and `ONBOARDING_INTERVIEW`. Baseline
   derivation is a required onboarding step (ADR 0048 §4), so a cut-off section now fails the
   onboard; a ceiling is insurance, not spend (ADR 0119 §2). ADR 0116/0119's class-D table value
   (8000 in `config.example.json`) is not changed. This is a hosted per-agent override only.

## Consequences

- Behaviour changes for every call site at once: an agent that used to return a slightly cut-off
  narrative now fails loudly. The fix is that agent's `max_tokens`, never catching the error.
- `ClaudeAgentSDKClient` exposes no finish reason and is unchanged.
- A cut-off **baseline** section fails the onboard (`derive_baseline` re-raises); a cut-off
  interview or repo-profile pass is best-effort and shows as that step's `error`.
- Rejected: validating JSON in `baseline_deriver` only. It fixes one consumer and leaves every
  prose consumer storing half a report.
