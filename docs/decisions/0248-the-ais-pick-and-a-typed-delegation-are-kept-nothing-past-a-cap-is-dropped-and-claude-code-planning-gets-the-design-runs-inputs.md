# 0248. The AI's pick and a typed delegation are kept, nothing past a cap is dropped, and Claude Code planning gets the Design run's inputs

**Status:** Accepted — code built 2026-10-03, owner demo pending
**Date:** 2026-10-03
**Stream:** `agent-context`
**Request:** [10-dossier-flow-fixes-after-sms-request](../constitution/requests/10-dossier-flow-fixes-after-sms-request/request.md)
**Builds on:** [ADR 0246](0246-the-design-run-waits-for-its-questions-a-decision-is-asked-once-and-ai-can-decide-is-a-recorded-delegation.md) (AI can decide), [ADR 0247](0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md) (reading pass), [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (split, never cut), [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) (plugin contract).
**Supersedes in part:** ADR 0247 §3's "≤ 12,000 characters" filter on linked build-command pages; ADR 0247's Consequences line "Claude Code's `plan-context` is unchanged". **Corrects:** spec phase-b/88 VD5's delegated answer line, for a typed delegation only.

## Problem
A review of commit 9ad08cf found four gaps. (1) The AI's pick was set on the spec's verified decision rows, then removed when the spec was saved, so the signer always read "its choice was not stated". (2) A typed "AI can decide, but keep it on the device" reached the run as the bare button text; the person's condition was lost. (3) Three places still cut text past a cap: the repo profile's rest, a linked command page over 12,000 characters, and the text past every cap in Claude Code's `plan-context`. (4) Claude Code planning did not get the security and UX conditions or the build commands that the hosted Design run reads.

## Decision (owner-closed 2026-10-02 — statements in the request's `statements.md`)
1. **The AI's pick is kept.** A `decisions_verified` row keeps `delegated_to_ai` (only when true) and `ai_choice` (a string, `""` when the model stated none) when the spec packet is saved, and on the build-gate card's copy. The AI still decides the answer from the question and the feature request.
2. **A typed delegation keeps the person's words.** When the answer is more than the bare "AI can decide", the answer line is `A (delegated to the AI by {who}): {answer} — the AI picks and states which option it chose`. A bare answer keeps the VD5 line. Every planning prompt's `## AI choices` rule says: obey any condition the person wrote after "AI can decide". The signer's row shows that condition.
3. **Nothing past a cap is dropped.** The repo profile's rest goes to the ADR 0247 reading pass (key `repo_profile`, `pass_chars` on its row). A linked build-command page is kept whatever its size (it must still name a run command); the loader cap and the reading pass handle size. Text in the UI may be collapsed; what is saved and read is whole.
4. **Claude Code planning gets the same inputs.** `agent-cli plan-context` adds three keys: `build_commands`, `gate_conditions`, and `not_in_slots` (`[{key, text}]` — the text past each cap). No reading pass there: the Claude Code session reads it. The feature-planning skill requires `### Required checks` and a final Verify task with the exact commands, as the hosted Design prompt does. Plugin 0.6.19.

## Rejected
Raising the caps (still cuts on a bigger repo); a separate model call in `plan-context` (the Claude Code session is already the reader).

## Consequences
No migration. The plan-context output gains keys only (old readers ignore them). A large linked command page adds reading-pass calls to a hosted run. A real model's quality on the new inputs is not checked here.
