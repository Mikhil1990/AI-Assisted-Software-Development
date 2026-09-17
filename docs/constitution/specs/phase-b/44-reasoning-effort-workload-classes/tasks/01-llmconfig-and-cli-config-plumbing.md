# tasks/01 — `LLMConfig` gains `reasoning_effort`, `cli_config.py` resolves it, Fireworks sends it

**Stream `agent-context`. No migration. No SPA. No agent prompt changes.** Three files:
`agent_core/models/client.py`, `agent_core/cli_config.py`, `agent_core/models/providers.py`
(defaults only, if needed).

## ⚠️ Before you start

- Read [ADR 0156](../../../../../decisions/0156-reasoning-effort-joins-the-workload-class-table-measured-not-assumed.md)
  in full — its measurement tables are why the values in tasks/02 are what they are; this task
  only builds the plumbing, it does not re-derive the values.
- Read `agent_core/cli_config.py:1-129` in full — `max_tokens`'s resolution
  (`_first(os.environ.get(f"AGENT_LLM_MAX_TOKENS{agent_env_suffix}"), agent_data.get("max_tokens"),
  llm_data.get("max_tokens"), os.environ.get("AGENT_LLM_MAX_TOKENS"))`, `:115-120`) is the exact
  pattern `reasoning_effort` follows — same four-source priority order, same shape.
- Read `agent_core/models/client.py:101-121` (`LLMConfig`) and `:219-249` (`_call_fireworks`) —
  `top_p`/`top_k` are the precedent for "send a field only when it differs from doing nothing":
  `top_p` is sent only when `!= 1.0`, `top_k` only when not `None` (`:238-241`).
- **Closed, not a choice:** `reasoning_effort` is sent **only** in `_call_fireworks` — not
  `_call_openai`, not `_call_anthropic`. ADR 0156 only measured the Fireworks endpoint; sending an
  unverified field to the other two providers is exactly the kind of unmeasured assumption this
  ADR exists to stop making.
- Do **not** run `pytest` — the user runs tests later. Mark the count owed by the user.

## Steps

1. **`LLMConfig`** (`client.py:101-121`): add
   `reasoning_effort: Optional[str] = Field(default=None, description="Fireworks reasoning_effort — low/medium/high/xhigh/max; None sends nothing (ADR 0156)")`.
2. **`create_config_from_dict`** (`providers.py:44-75`): add the same pass-through the other
   optional fields get —
   `if "reasoning_effort" in data and data["reasoning_effort"]: config.reasoning_effort = data["reasoning_effort"]`.
3. **`cli_config.py::load_config`**, immediately after the `temperature` block (`:123-125`):
   ```python
   reasoning_effort = _first(
       os.environ.get(f"AGENT_LLM_REASONING_EFFORT{agent_env_suffix}"),
       agent_data.get("reasoning_effort"),
       llm_data.get("reasoning_effort"),
       os.environ.get("AGENT_LLM_REASONING_EFFORT"),
   )
   if reasoning_effort is not None:
       config_dict["reasoning_effort"] = reasoning_effort
   ```
   Same four-source order as `max_tokens`; unlike `max_tokens` there is no hardcoded fallback
   here — a class with no entry sends nothing and gets GLM-5.3's unnamed default, which is a
   pre-existing, known state (ADR 0156 § "the unset default is not max"), not a new risk.
4. **`_call_fireworks`** (`client.py:229-241`): after the `top_k` conditional, add
   `if self.config.reasoning_effort: payload["reasoning_effort"] = self.config.reasoning_effort`.
   Do not add it to `_call_openai` or `_call_anthropic` (see Before-you-start).

## Evaluation Criteria

- `python -c "from agent_core.models.client import LLMConfig; print(LLMConfig().reasoning_effort)"`
  prints `None`.
- `python -c "from agent_core.cli_config import load_config; from pathlib import Path; c = load_config(Path('.'), agent='audit'); print(c.reasoning_effort)"`
  prints whatever tasks/02 sets `audit` to in `config/local.json` (expected `low` once tasks/02 is
  done — if run before tasks/02, prints `None`, which is also correct given the current config).
- `AGENT_LLM_REASONING_EFFORT_AUDIT=max python -c "..."` (same call) prints `max` — confirms the
  env var takes priority over the config file, exactly like the existing `max_tokens` override.
- Reading `client.py`'s `_call_openai` and `_call_anthropic` bodies confirms neither references
  `reasoning_effort` — grep `grep -n reasoning_effort agent_core/models/client.py` shows exactly
  one occurrence outside the `LLMConfig` field definition, inside `_call_fireworks`.
- `uv run pytest` — record before/after counts; note any pre-existing failures separately from any
  this task introduces.
