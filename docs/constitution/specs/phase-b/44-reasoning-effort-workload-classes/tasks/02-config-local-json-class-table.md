# tasks/02 — the class table gains the `reasoning_effort` column

**Stream `agent-context`. Depends on tasks/01** (the field must resolve before setting it does
anything). One file: `config/local.json`. No migration, no SPA.

## ⚠️ Before you start

- Read [ADR 0156](../../../../../decisions/0156-reasoning-effort-joins-the-workload-class-table-measured-not-assumed.md)'s
  decision table in full — every value below is copied from it verbatim; this task does not
  re-derive or adjust any value.
- Read `config/local.json`'s current `llm.agents` block in full, including every `_class_*`
  comment key — those comment keys are the class table's authored home today and must stay
  consistent with what the real entries say (ADR 0069 §3.3: "the class table is the unit of
  change").
- **Closed, not a choice:** `xhigh` and `none` are not used anywhere in this task (ADR 0156 VD6).
  If a value here doesn't match the table below, that's a transcription error, not a place to use
  judgment.

## Steps

Add `"reasoning_effort": "<value>"` to each existing agent entry, per ADR 0156's table:

| Agent key | `reasoning_effort` |
|---|---|
| `change_impact` | `max` |
| `product_understanding` | `high` |
| `pr_review` | `high` |
| `feature_planning` | `high` |
| `audit` | `low` |
| `infra_audit` | `low` |
| `devops` | `low` |
| `sre` | `low` |
| `infrastructure` | `low` — this key now covers **only the narration call**; see tasks/03 for the propose call's own key |
| `auto_persona_decision` | `low` |
| `baseline_deriver` | `high` |
| `session_digest` | `high` |
| `onboarding_interview` | `high` |

`shape_review` and `skill_compile` are pinned in code, not this file (per the existing comment) —
leave them; tasks/01's plumbing still applies if their call sites pass a config object, confirm
during this task whether they read `config/local.json` at all before skipping them.

Add five new entries (three closing ADR 0116 §3's deferred gap, three never classified before):

```json
"repo_profile_deriver": {
  "provider": "fireworks",
  "model": "accounts/fireworks/models/glm-5p3-flash",
  "reasoning_effort": "high"
},
"connector_remediation": {
  "provider": "fireworks",
  "model": "accounts/fireworks/models/glm-5p3-flash",
  "reasoning_effort": "high"
},
"connector_escalation": {
  "provider": "fireworks",
  "model": "accounts/fireworks/models/glm-5p3-flash",
  "reasoning_effort": "low"
},
"enum_answer_match": {
  "provider": "fireworks",
  "model": "accounts/fireworks/models/glm-5p3-flash",
  "reasoning_effort": "low"
},
"critical_field_clarification": {
  "provider": "fireworks",
  "model": "accounts/fireworks/models/glm-5p3-flash",
  "reasoning_effort": "low"
}
```

Update the `_class_*` comment keys to mention `reasoning_effort` alongside the model each already
names, so the comments stay the authored explanation of the table rather than drifting from it
(ADR 0069 §3.3).

Confirm `config/config.example.json` (the checked-in template new environments copy) either
mirrors this or intentionally omits per-agent detail — read it before deciding whether it needs
the same entries.

## Evaluation Criteria

- `python -c "import json; d = json.load(open('config/local.json')); a = d['llm']['agents']; print(all('reasoning_effort' in v for k, v in a.items() if isinstance(v, dict) and k not in ('feature_build', 'code_correction')))"`
  prints `True` — every Fireworks-routed agent entry (i.e. not the two class-E entries, which stay
  `claude-agent-sdk` and get no `reasoning_effort`) has the field.
- `python -c "import json; d = json.load(open('config/local.json')); print(d['llm']['agents']['change_impact']['reasoning_effort'])"`
  prints `max`; the same check for `audit`, `infra_audit`, `devops`, `sre`, `infrastructure`,
  `auto_persona_decision` prints `low`; for `product_understanding`, `pr_review`,
  `feature_planning`, `baseline_deriver`, `session_digest`, `onboarding_interview`,
  `repo_profile_deriver`, `connector_remediation` prints `high`; for `connector_escalation`,
  `enum_answer_match`, `critical_field_clarification` prints `low`.
- `grep -c '"xhigh"\|"none"' config/local.json` prints `0`.
- `uv run pytest` — record before/after counts against tasks/01's baseline.
