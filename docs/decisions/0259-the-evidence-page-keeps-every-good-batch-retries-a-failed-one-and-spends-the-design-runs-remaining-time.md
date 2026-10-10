# 0259. The evidence page keeps every good batch, retries a failed one, and spends the Design run's remaining time

**Status:** Accepted — owner-directed code-lane change 2026-10-05
**Date:** 2026-10-05
**Stream:** `agent-context`
**Request:** none — owner-directed bug fix (the ADR 0209 §1 exception). Seen on request `decbcfa9-0212-4ebb-a093-0e22043e3cb8`.
**Amends:** [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §1 (spec phase-b/92 VD4 shape, VD5 failure rule, VD10 where the limit lives); [ADR 0249](0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md) §1 (a per-call wait for the evidence step only).
**Builds on:** [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) (protocol unchanged), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (failure never blocks), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) (an empty reply raises), [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (split, never cut).

## Problem
On 2026-10-04 the Design run for request `decbcfa9-…` read 166,814 source characters in 10 evidence calls.
Calls 1–8 succeeded. Call 9 timed out at 640 s, twice (the client retries a timeout once). The step then
returned `failed` with `items: []`, so eight good batches were lost. Claude Code's Mode A had nothing to test.
The job ran 3,327 s of its 3,600 s limit. A killed Design run submits nothing, so the evidence step must not
spend time it does not have.

## Decision
1. **Keep every good batch.** Status is `written` (all batches read, ≥ 1 item), `empty` (all read, 0 items),
   `partial` (≥ 1 batch read and ≥ 1 batch failed or not read) or `failed` (no batch read). A new optional key
   `failed_batches: [{"batch", "of", "sources", "error"}]` is present on `partial` and `failed`. `sources` names
   what the batch held (`brain 04`, `repo_docs <page_key>`), so a reader knows what was not checked. `error`
   stays one summary line for old readers. De-duplication and `E1…En` ids run over the kept items in source
   order, as before (VD3).
2. **Retry a failed batch once.** After the client's own retries, the evidence step tries a failed batch one
   more time, for any exception, only when ≥ 300 s are left. The Design call is not changed.
3. **Spend the run's remaining time, never more.** Evidence deadline = run start + `DESIGN_TIMEOUT_SECONDS` −
   300 s reserve (submit, packet write, clone cleanup) = start + 3,300 s. Run start is `time.monotonic()` at the
   top of `cmd_plan`. Every evidence HTTP attempt — the client's own timeout retry included — waits
   `min(1200 s, seconds left before the deadline)`. A batch is not started with < 120 s left; it and every batch
   after it are listed as "not read — the run's 60-minute limit was near".
   *Owner, 2026-10-05:* the wait is deadline-aware (chosen over halving the wait, and over turning off the
   client's retry), because a fixed 1,200 s wait retried by the client could run 2,400 s past the deadline.
4. **How the wait reaches the client.** `agent_core/models/client.py::read_timeout(client, deadline, cap)` is a
   context manager. It sets `_read_timeout_override` on a `UnifiedLLMClient` and clears it on exit, also on an
   exception. `_read_timeout` uses it when set. On any other client (`ClaudeAgentSDKClient`, stubs) it does
   nothing. Only the evidence step uses it, so every other call waits exactly as ADR 0249 §1 says.
5. **One home for 3,600.** `DESIGN_TIMEOUT_SECONDS` moves to `agent_core/evidence_page.py`;
   `agent_monitoring/api/_helpers.py` imports it. `agent_core` never imports `agent_monitoring`, and the
   evidence step needs the number, so the constant lives on the `agent_core` side.
6. **Every reader shows what was not read.** The work file, the Design card and the job line print a "not
   checked" line for `partial` and the batch list for `failed`. The `feature-build` skill tests the listed items
   and tells the developer which parts were not read. Old packets read and render as before.

## Rejected
- Raising `DESIGN_TIMEOUT_SECONDS` (owner: the 3,600 s limit stays).
- A config field for the evidence wait (ADR 0249 rejected a per-agent knob; the value is derived, not chosen).
- Changing the `LLMClient` protocol to take a timeout (a seam change for one caller, ADR 0005).
- Reading less to save time — fewer sources, bigger batches, a shorter prompt (ADR 0244 §7).
- A fixed 1,200 s wait (the client's own retry doubles it past the deadline).

## Consequences
No migration, no new job type, env var, config field or packet type. Plugin 0.7.4 (SKILL.md Step 2). A long
Design call leaves less time for evidence, so a slow run now ends `partial` instead of `failed`. Real model
batch times are not measured here.
