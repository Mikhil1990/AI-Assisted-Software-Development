# Task 02: Capture at the engines (usage + effective-prompt hash)

**Spec:** [Cost, Token & Prompt-Version Telemetry](../spec-plan.md) — Verified Decisions VD3, VD4, VD5, VD7, VD8
**Depends on:** task 01 (the columns, `LLMUsage`, `ContextBus` fields, and `finish_run_record` wiring must exist).
**Stream:** `agent-context`
**Decisions:** all closed — [ADR 0046](../../../../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §2 (side-channel `last_usage`, **not** a `call()` return-type change) and §3 (one hash per run, primary agent, effective prompt, hash-only).

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv run pytest`. Note the count task 01 closed at.
2. **`call(system_prompt, user_content) -> str` does not change.** ADR 0046 §2. It is a K1 seam already covered by the ADR — do not widen it further, do not change the return type. The only new surface is the `last_usage` attribute task 01 declared.
3. **`last_usage` is per client instance, per call, and best-effort.** It reflects the most recent successful `call()`. If the provider response has no `usage` / the SDK `ResultMessage` lacks `total_cost_usd`, the missing fields stay `None` and **nothing raises** — a telemetry gap must never fail a run (named Review Note).
4. **Accumulate, never overwrite.** A run runs Product Understanding on one client instance and the primary agent on another. Both call `context.accumulate_llm_usage(self.llm_client.last_usage)`. The `ContextBus` totals are the sum.
5. **The hash is over the EFFECTIVE prompt.** VD7 / the spec's first Review Note. Compute it *after* the detection-mode block is appended and *after* the repo override (if any) has replaced the packaged `system.md` / `user_template.md` — i.e. on the exact `system_prompt` and `user_content` strings passed to `self.llm_client.call(...)`. A hash taken before the append or before the override read is the wrong stamp.
6. **Last writer wins.** For `correct`, Change Impact runs then Code Correction — Code Correction's `context.prompt_hash =` assignment is the one that survives, and that is correct (the run's headline artifact is the correction). Do not add an action→agent map; ordering already gives the right answer. Product Understanding does **not** set `prompt_hash`.

---

## Steps

1. **`effective_prompt_hash` helper** (VD7). Put it in `agent_core/agents/base.py` if that file has no heavy imports; otherwise `agent_core/agents/_prompt_hash.py`. Signature `effective_prompt_hash(system_prompt: str, user_content: str) -> str`, body `"sha256:" + hashlib.sha256((system_prompt + "\x00" + user_content).encode("utf-8")).hexdigest()[:16]`. Total length 23 chars.

2. **`ClaudeAgentSDKClient._call_async`** (`agent_core/models/agent_sdk_client.py`, VD5). In the `isinstance(message, ResultMessage)` branch, before/after the `is_error` check, on a **non-error** result set:
   ```python
   usage = getattr(message, "usage", None) or {}
   self.last_usage = LLMUsage(
       cost_usd=getattr(message, "total_cost_usd", None),
       input_tokens=(usage.get("input_tokens") if isinstance(usage, dict) else getattr(usage, "input_tokens", None)),
       output_tokens=(usage.get("output_tokens") if isinstance(usage, dict) else getattr(usage, "output_tokens", None)),
   )
   ```
   Reset `self.last_usage = None` at the top of `_call_async` so a retry that fails does not leave a stale value. Confirm the actual `ResultMessage.usage` shape against the installed `claude-agent-sdk` version and adjust the key names — but keep every access guarded.

3. **`UnifiedLLMClient`** (`agent_core/models/client.py`, VD4). In each of `_call_fireworks`, `_call_openai`, `_call_anthropic`, on `response.status_code == 200`:
   - Fireworks / OpenAI: `u = data.get("usage") or {}`; `input_tokens = u.get("prompt_tokens")`, `output_tokens = u.get("completion_tokens")`.
   - Anthropic: `u = data.get("usage") or {}`; `input_tokens = u.get("input_tokens")`, `output_tokens = u.get("output_tokens")`.
   - All three: `self.last_usage = LLMUsage(cost_usd=None, input_tokens=input_tokens, output_tokens=output_tokens)`.
   Set `self.last_usage = None` at the top of `call()` so a failed call leaves no stale value.

4. **Primary agents set `prompt_hash` + accumulate usage** — for each of `ChangeImpactAnalysisAgent` ([agent_core/agents/change_impact.py](../../../../../../agent_core/agents/change_impact.py)), `CodeCorrectionAgent`, `FeaturePlanningAgent`, `FeatureBuildAgent`, `PRReviewAgent`: locate the line that builds the final `system_prompt` / `user_content` and calls `self.llm_client.call(...)`. Immediately **before** the call: `context.prompt_hash = effective_prompt_hash(system_prompt, user_content)`. Immediately **after** the call: `context.accumulate_llm_usage(self.llm_client.last_usage)`. For agents that make more than one LLM call, accumulate after each and hash the call that produces the primary artifact.

5. **`ProductUnderstandingAgent`** — after its `self.llm_client.call(...)`, add `context.accumulate_llm_usage(self.llm_client.last_usage)` only. It does **not** set `prompt_hash`.

6. **Tests** (K7 — confirm with the user). `tests/agent_core/` — with a fake `LLMClient` whose `call()` sets `self.last_usage = LLMUsage(cost_usd=0.01, input_tokens=10, output_tokens=5)`:
   - running a two-agent pipeline (PU + Change Impact) leaves `context.llm_input_tokens == 20`, `context.llm_cost_usd == 0.02` (accumulation).
   - `context.prompt_hash` is set and is 23 chars, `sha256:` prefixed.
   - a fake client whose `call()` leaves `last_usage = None` → `context.llm_*` stay `None`, no exception.
   - `effective_prompt_hash` changes when `ChangeImpactAnalysisAgent(detection_mode="strict")` vs `None` (the detection-mode block changes the effective system prompt).

---

## Evaluation Criteria

- [ ] `call(system_prompt, user_content) -> str` signature **unchanged** in both clients (`git diff` shows only additions inside the methods, no signature edit)
- [ ] A real SDK-engine run (`agent-cli impact --local` with the SDK engine configured) records **non-null** `cost_usd`, `input_tokens`, `output_tokens`, `prompt_hash` — verify via `GET /api/runs/{id}` or `db.get_run`
- [ ] A legacy-engine run (Fireworks/OpenAI/Anthropic configured) records non-null `input_tokens` / `output_tokens`, **null** `cost_usd`, non-null `prompt_hash`
- [ ] `agent-cli impact --local --detection-mode strict` and the same without produce **different** `prompt_hash` values on two runs of the same diff
- [ ] Fake-client accumulation test: PU + primary agent → summed totals on the `ContextBus` (new test)
- [ ] `last_usage = None` path → `context.llm_*` stay `None`, run still succeeds (new test)
- [ ] `uv run pytest` passes at ≥ baseline + new tests
- [ ] `grep -rn "prompt_hash" agent_core/agents/` shows exactly the five primary agents assigning it (not PU)

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` per §2.3.1 — which engines were actually exercised (SDK / which legacy provider) and which were not, test count before/after, files touched, and that task 03 (surfaces) is next.
- If a criterion could not be verified (e.g. no legacy provider key available locally), name it individually with why — in the log and to the user.
- Reconcile every doc section the `docs_sync` hook names. `map/05-public-surfaces.md` — the `LLMClient` protocol note gains `last_usage`.
