# 0268. Feature planning runs on GLM-5.3 Flash at high effort, as a measured trial

**Status:** Accepted — owner-directed trial 2026-10-13; revert is one config line
**Date:** 2026-10-13
**Stream:** `agent-context`
**Request:** none — owner-directed change (the ADR 0209 §1 exception).
**Supersedes in part:** [ADR 0117](0117-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md) / [ADR 0156](0156-reasoning-effort-joins-the-workload-class-table-on-live-measurement-not-doc-claims.md) — for the `feature_planning` key only. Every other class-A key keeps DeepSeek.
**Builds on:** [ADR 0260](0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md) (the per-call log line this trial is measured with).

## Problem
Prod `AppTraces`, 2026-10-10 to 2026-10-12 (30 logged calls, all `feature_planning` on `deepseek-v4p1-flash`, effort `high`):

- The big plan call (Analysis, `level-2`, Design) takes 120–156 s. About 110–145 s of it is thinking before the first word. It makes 15–24k thinking tokens and writes 2–3k tokens of answer (86–93% thinking).
- Six reading calls per run (12–30 s each, about 100 s per job) copy page text into notes, at `high`, 70–80% thinking.
- Input size is not the cost: first byte arrives in about 2 s at 50k input tokens. Writing speed is about 150 tokens per second. The model is not slow per token; it writes a lot of thinking.
- The page picker (ADR 0261) kept 41 of 41 and 39 of 41 pages, so input did not fall either.

## Decision
1. `feature_planning` in `config/config.example.json` (the file the image ships and prod reads, ADR 0130; `config/local.json` is gitignored and is edited the same way for local runs) moves to `accounts/fireworks/models/glm-5p3-flash`. Effort stays `high`, `max_tokens` stays 32000. Changing the model alone keeps the trial to one variable.
2. This covers every call that shares the key: the plan call, the reading calls, the pick call (a low-effort copy), and the evidence step.
3. This is a **trial**, not a new class assignment. The pass test is below.

## Why GLM
ADR 0156 measured GLM-5.3 at `high` using 19 thinking tokens on a multi-step test problem, against 72 for DeepSeek. The owner has not seen GLM-5.3 Flash be slow in general use.

## What is not known (the owner accepted these)
- GLM on this task, at 50k input, has not been measured. ADR 0122 recorded GLM spending a whole 4,000-token budget on thinking on a hard real prompt with effort unset.
- **Cost may rise.** ADR 0117 chose DeepSeek because its cached input is cheap: a 96% cache hit on this agent's prompt (see the comment above `feature_planning.py` line 400). GLM does not cache this prompt. The plan call reads about 50k tokens two or three times per request.
- Plan quality on GLM is not compared.

## Pass test (next real feature, against the 2026-10-12 numbers)
| Check | DeepSeek baseline | Pass |
|---|---|---|
| Big call total time | 120–156 s | clearly lower |
| Big call thinking tokens | 15–24k | clearly lower |
| Reading calls per job | ~100 s | clearly lower |
| Saved spec | — | no fact missing against a DeepSeek spec of the same request |
| Fireworks cost per run | — | not much higher |

Read it from `AppTraces` (`llm_call` lines). If any check fails, set the `feature_planning` key back to `deepseek-v4p1-flash`. If time falls but quality drops, keep GLM for the reading calls only (split by a copy of the config, as the pick call does) and revert the big call.

## Rejected
- **Lower DeepSeek to `medium` first.** ADR 0156 found the lever mild on DeepSeek, and the owner does not trust lower effort for planning.
- **Replay one request on both models before the change.** Owner chose to trial it live.
