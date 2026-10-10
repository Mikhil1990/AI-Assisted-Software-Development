# 0260. Fireworks calls stream, wait by idle time with a total cap, and log one line per call

**Status:** Accepted — owner-directed code-lane change 2026-10-10
**Date:** 2026-10-10
**Stream:** `agent-context`
**Request:** none — owner-directed fix (the ADR 0209 §1 exception). Seen on request `decbcfa9-0212-4ebb-a093-0e22043e3cb8`.
**Amends:** [ADR 0249](0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md) §1 (the read timeout becomes an idle limit by effort, under an unchanged total cap) and its *Rejected* line on streaming (now built, Fireworks only).
**Works with:** [ADR 0259](0259-the-evidence-page-keeps-every-good-batch-retries-a-failed-one-and-spends-the-design-runs-remaining-time.md) §4 (the evidence override sets the total cap; the idle limit sits under it).
**Builds on:** [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) (protocol unchanged), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) / [ADR 0132](0132-any-reply-the-provider-marks-as-cut-off-raises-at-the-client.md) (a cut-off reply raises), [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (never cut what is read).

## Problem
On 2026-10-04 an evidence call timed out at 640 s, twice. A non-streaming Fireworks call sends no byte until the
whole reply, thinking included, is done. So the "read timeout" is really a total wait: a stuck or queued call
looks the same as a slow one, and we learn after 11 minutes. Nothing logged how long each call took, how much
it thought, or what the rate-limit headers said.

Measured 2026-10-10, one streaming call each at effort `high`, `max_tokens` 4,000:
`deepseek-v4p1-flash` first byte 1.5 s, reasoning deltas stream from the first byte, largest gap between chunks
0.28 s (p95 0.03 s); `glm-5p3-flash` first byte 0.7 s, largest gap 0.23 s. Both send `finish_reason` in the
second-last chunk and `usage` (with `reasoning_tokens`) in the last. The only limit header is
`X-Ratelimit-Over-Limit: no`.

Also measured 2026-10-10: the hosted App Insights workspace held **zero** `AppTraces` rows over 7 days. The
web process starts through `uvicorn.run(create_app())`, which never runs `agent_core/cli/_common.py`'s
`basicConfig`, so the root logger stays at WARNING and every INFO line from our code was dropped before the
exporter's handler. The worker's subprocess output was kept only in memory.

## Decision
1. **Fireworks calls stream.** `_call_fireworks` sends `stream: true` (plus `stream_options.include_usage`)
   and reads the SSE lines to `data: [DONE]`. It returns the joined `content` deltas, exactly the text the
   non-streaming call returned. `reasoning_content` is counted, never returned. `finish_reason` and `usage`
   come from the final chunks and pass through the same `_capture_openai_usage` and ADR 0122 guard as before.
   The `openai` and `anthropic` paths do not change.
2. **Wait by idle time.** With a streamed body the read timeout is the gap between bytes. The idle limit is set
   by `reasoning_effort`: `high`/`xhigh`/`max` 300 s, `medium` 180 s, `low` 90 s, unset 180 s. Named constants
   in `client.py`, no config field.
3. **The total cap is unchanged.** Each call still ends at `max(90, max_tokens / 50)` s (640 s at 32,000). A
   timer closes the stream at the cap, so no call waits longer than before. The idle limit is never above the
   total cap.
4. **ADR 0259's override.** Inside `read_timeout(client, deadline, cap)` the total cap is
   `min(cap, deadline − now)`. No request is sent past the deadline. The idle limit is clamped under that cap.
5. **Retries.** A stall or a total-cap timeout is a `ReadTimeout`, retried once (ADR 0249 §2). 429 and 5xx keep
   their backoff. A stream that breaks mid-way — a dropped connection, a line that is not JSON, an error sent inside the stream, or no
   `[DONE]` — is a failed attempt, retried like a dropped connection: partial text is never returned.
6. **One log line per attempt.** `llm_call provider= model= effort= max_tokens= attempt= outcome= status=
   connect_s= first_byte_s= first_content_s= total_s= chunks= reasoning_chars= content_chars= prompt_tokens=
   completion_tokens= reasoning_tokens= finish_reason=` and `hdr.<name>=<value>` for every response header whose
   name contains `limit`. `outcome` is `ok｜idle_timeout｜total_timeout｜http_<code>｜error｜empty｜truncated` (`truncated`: cut off at `max_tokens` with some text, ADR 0132). Never the
   prompt, the reply, the key or an `authorization` header.
7. **The line reaches the owner's reader.** The orchestrator re-logs each captured line holding `llm_call provider=` from a job's
   subprocess, prefixed with the job id. When App Insights is configured, `telemetry.configure_azure_monitor`
   sets the two loggers that carry `llm_call` lines (`agent_core.models.client`, `agent_core.orchestrator`) to
   INFO, so those lines reach `AppTraces`, where
   `agent-cli logdigest --all` reads them. *Owner, 2026-10-10:* fix the export in this change, instead of an
   infra setting or a later backlog item. The worker's start line now logs the job's action at INFO and its argv only at
   DEBUG, because a replayed `plan` job's argv carries the customer's request text.

## Rejected
- A config field for the idle limit (ADR 0249 rejected a per-agent knob; the value follows from effort).
- Raising the total cap (no call may wait longer than today).
- Changing the `LLMClient` protocol (ADR 0005; the change is inside one adapter).
- WebSocket (Fireworks documents streaming over SSE for chat completions).
- A client-side request limiter (no evidence of need: `serverless-inference-rpm` 20,000, usage 0).
- A new table for the log (a migration; App Insights already holds request telemetry).
- Raising all of `agent_core`/`agent_monitoring` to INFO (exports every INFO line, some carrying paths or argv,
  for no reader). Raising the root logger to INFO (would also export the Azure SDK's own per-request INFO lines, including the
  exporter's own calls).
- Turning on App Service container logging (an infra setting; does not reach `logdigest`).

## Consequences
No migration, no new env var, config field or job type. A stuck call now fails after its idle limit (300 s at
high) instead of 640 s. The model client's and the job worker's INFO lines now reach App Insights, so its trace volume and
cost go up a little. Real stall rates on prod, and whether the INFO volume is acceptable, are not measured here.
