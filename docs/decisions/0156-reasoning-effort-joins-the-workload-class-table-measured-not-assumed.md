# 0156. `reasoning_effort` joins the workload-class table, on live measurement, not doc claims

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0268](0268-feature-planning-runs-on-glm-5p3-flash-at-high-effort-as-a-measured-trial.md) moves `feature_planning` to GLM-5.3 Flash (trial); other class-A keys keep DeepSeek.
**Date:** 2026-09-18

Amends [ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)'s
table with a `reasoning_effort` column, adds one new class (**C′**), and closes the three-agent
gap ADR 0116 §3 deferred on purpose (`onboarding_interview`, `repo_profile_deriver`,
`connector_remediation`) plus three agents no prior ADR ever classified (`connector_escalation`,
`enum_answer_match`, `critical_field_clarification`). Extends the
[ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)
→ 0116 → [0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md)
→ [0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md) →
[0121](0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md) →
[0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
lineage; supersedes nothing. Does not reopen ADR 0122's `max_tokens` ceilings (§4 below).

## Context

Every Fireworks call omits `reasoning_effort` today (`agent_core/models/providers.py:5-15`,
`client.py:219-249`). ADR 0122 found this expensive on `change_impact`: at `max_tokens=4000` the
model spent the whole completion budget on `reasoning_content` and returned empty `content` on
3/3 measured runs. The fix there was a higher ceiling — insurance, not spend. The `reasoning_effort`
lever itself was never pulled.

**The premise this decision started from was wrong, and checking it changed the shape of the
work.** The model in use is `glm-5p3-flash` — **GLM 5.3**, not 5.2 as first assumed — and
Fireworks' own documentation is internally inconsistent about what `reasoning_effort` does for it:
one doc page lists only `low`/`medium`/`high` with no per-model matrix; the API reference claims
the full `low/medium/high/xhigh/max/none/adaptive` set is confirmed only for GLM-4.7 and GLM-5.2,
not 5.3; third-party sources claim GLM-5.3-Flash takes only `low/high/max`. None of that matched
a live test run before this ADR was written (`reasoning_effort="low"` returned **zero**
`reasoning_tokens`, not "collapsed to high" as the doc-reading first assumed). So this ADR is
grounded entirely in **live measurement against the real endpoint** (`config/local.json`'s
production key, 2026-09-18), the same evidentiary standard ADR 0116 used to verify model slugs
before pinning them.

### Measurement 1 — `glm-5p3-flash`, trivial prompt ("capital of France, one word")

| `reasoning_effort` | Result | `reasoning_tokens` | `completion_tokens` |
|---|---|---|---|
| *(unset — today's default)* | 200 | 24 | 27 |
| `none` | **HTTP 400** — `"GLM-5.3 is a thinking-only model; disabling thinking (reasoning_effort='none') is not supported."` | — | — |
| `low` | 200 | 0 | 3 |
| `medium` | 200 | 0 | 3 |
| `high` | 200 | 0 | 3 |
| `xhigh` | 200 | 71 | 74 |
| `max` | 200 | 16 | 19 |

### Measurement 2 — `glm-5p3-flash`, a real multi-step reasoning prompt (two-trains word problem)

| `reasoning_effort` | `reasoning_tokens` | `completion_tokens` |
|---|---|---|
| *(unset)* | 49 | 182 |
| `low` | 3 | 73 |
| `high` | 19 | 96 |
| `max` | 150 | 262 |

### Measurement 3 — `deepseek-v4p1-flash`, same word problem

| `reasoning_effort` | `reasoning_tokens` | `completion_tokens` |
|---|---|---|
| *(unset)* | 82 | 159 |
| `low` | 45 | 122 |
| `high` | 72 | 148 |
| `max` | 61 | 136 |

## What the measurement actually says

1. **GLM-5.3 has no off switch.** `none` is a hard 400, not a silent no-op — "thinking-only model."
   Any call site that needs zero reasoning has to use `low`/`medium`/`high` (all three measured
   near-zero on both prompts) rather than expect a real disable.
2. **`low`, `medium`, and `high` are, in practice, the same near-zero-reasoning tier for GLM-5.3
   on both prompts tested** — 0, 0, 0 reasoning tokens on the trivial prompt; on the harder
   prompt `low` (3) and `high` (19) both stayed far below the unset default (49) and `max` (150).
   There is a real, measured gap between `low` and `high` on the harder prompt (3 vs 19 — `high`
   does let the model reason somewhat more when the problem needs it), so they are not
   *identical*, but both are the cheap tier next to `max`.
3. **`xhigh` is not "the same as max."** On the trivial prompt it produced *more* reasoning
   (71 tokens) than `max` (16) — the reverse of what was originally assumed. This ADR does not
   pin any class to `xhigh`: it is the least-measured value here (one data point, on a trivial
   prompt) and the one place doc claims and measurement most directly conflict. A class that
   might want it should measure it again on its own real prompt shape before adopting it.
4. **The unset default is not `max`.** It sits *between* the cheap tier and `max` on every
   measurement (24 vs 16 vs 0 on the trivial prompt; 49 vs 150 vs 3/19 on the hard one) and is not
   selectable by name — it is whatever GLM-5.3 does when the field is absent. Every class in this
   table now sends an explicit value; nothing is left to rely on this unnamed default again.
5. **DeepSeek V4.1 Flash accepts `reasoning_effort` and it has a real, much milder effect**
   (45–82 reasoning tokens across every value tested, on the harder prompt) — the API reference's
   claim that DeepSeek V4 only takes a different parameter (`reasoning_history`) does not hold for
   this model on this endpoint. The lever exists for class A but moves the needle far less than it
   does for GLM-5.3.

## Decision

**`reasoning_effort` becomes a column on the ADR 0069/0116 workload-class table**, resolved the
same way `max_tokens`/`temperature` already are — `AGENT_LLM_REASONING_EFFORT_<AGENT>` env var →
`agent_data["reasoning_effort"]` in `config/local.json` → `AGENT_LLM_REASONING_EFFORT` global env
var → the class default below — never a per-call-site knob except the one explicit split in §2.

| Class | Agent keys | Model | `reasoning_effort` | Why |
|---|---|---|---|---|
| **A** | `product_understanding`, `feature_planning` | `deepseek-v4p1-flash` | `high` | The DeepSeek lever is mild either way (§ measurement 3); `high` costs little more than `low` and keeps some reasoning for feature-planning's task breakdown and `product_understanding`'s persona-routing call. |
| **A′** | `change_impact` | `glm-5p3-flash` | `max` | Unchanged. This is the call ADR 0122 already found reasoning-hungry and truncation-prone, and it is real diff-risk analysis a human leans on — the one call this ADR keeps at the expensive tier on purpose. |
| **B** | `audit`, `infra_audit`, `devops`, `sre` | `glm-5p3-flash` | `low` | Narrates already-computed deterministic findings; no interpretation happens in the call, so the near-zero-reasoning tier measured above is the right fit, not a compromise. |
| **C** | `infrastructure` (narration call only, `:129`), `auto_persona_decision`, `shape_review`, `skill_compile`, `connector_escalation`, `enum_answer_match`, `critical_field_clarification` | `glm-5p3-flash` | `low` | Closed-input classification/extraction on fail-closed or fail-open paths; the measured near-zero tier returned correct, well-formed output on every test call. |
| **C′ — new: cloud-mutation proposal** | `infrastructure` (propose call only, `agents/infrastructure.py:157`) | `glm-5p3-flash` | `max` | Split from class C because this one call in `infrastructure.py` produces literal `az`/`gcloud`/`aws` commands a human runs against real customer infrastructure — the highest-consequence call in the whole table, and it was sharing a config entry with a read-only narration call three tiers cheaper in stakes. |
| **D** | `baseline_deriver`, `session_digest`, `onboarding_interview`, `repo_profile_deriver`, `connector_remediation` | `glm-5p3-flash` | `high` | Drafts prose or guidance a human ratifies, corrects, or follows later — worth more reasoning than class B/C's closed tasks, but not `change_impact`'s risk-analysis stakes. Closes ADR 0116 §3's deferred classification for the first three; `connector_remediation` and the newly-added `critical_field_clarification`/`connector_escalation`/`enum_answer_match` are placed by the same stakes read this ADR ran across all Fireworks call sites (repo-wide, 2026-09-18). |
| **E** | `feature_build`, `code_correction` | `claude-agent-sdk` | *(not applicable)* | Runs on the Claude Agent SDK engine, not the Fireworks chat-completions path this field belongs to. |

**Process-wide default** (any future agent with no class row): `high` — a deliberate middle,
matching how ADR 0116 already treats the model default as "a deliberate middle," not a class's
setting.

`none` is never used — it is a hard rejection on GLM-5.3, and DeepSeek was not tested against it in
this round. `xhigh` is not assigned to any class — see § point 3.

### 1. `infrastructure.py` splits into class C and class C′

Its two calls shared one `agent="infrastructure"` config entry despite a three-tier stakes gap
between them (§ table). This is the one call-site-level exception this ADR makes to "the class
table is the unit of change" (ADR 0069 §3.3) — and it is made explicitly, the same way
`change_impact` once split off class A into A′, not by accumulating a per-agent opinion.
Implementation (task file, not this ADR) routes the propose call through a distinct config key so
`load_config` can resolve a different `reasoning_effort`/model from the narration call.

### 2. Seven agents join the table

Three were left out **on purpose** by ADR 0116 §3 ("a separate decision with its own evidence"):
`onboarding_interview`, `repo_profile_deriver`, `connector_remediation`. Three were never
classified by any ADR: `connector_escalation`, `enum_answer_match`, and today's `critical_field_clarification`
(ADR 0155, added the same day as this one). All seven are class D or C above, placed by the
repo-wide stakes read this ADR's authoring session ran across every `LLMClient.call()` site.

### 3. `max_tokens` ceilings are not reopened

Every ceiling ADR 0122 raised (class A′ to 12000, class D to 8000) stays, regardless of the lower
`reasoning_effort` most classes now carry. The codebase's own language already treats these as
insurance, not spend (ADR 0116's class-D row: "the max_tokens 8000 ceiling STAYS — it is a
ceiling, not spend"). A class now spending far fewer reasoning tokens (class B/C measured at 0–3
vs. the unset default's 24–49) makes truncation *less* likely, not more, so there is no pressure to
lower a ceiling either — leaving it is free.

## Rejected

- **Trusting the doc-derived low/medium-collapse-to-high, max/xhigh-both-mean-Max premise this
  session started with.** Directly contradicted by measurement (§ table) on every axis: `none` is
  rejected outright, `low`/`medium`/`high` behave as one cheap tier rather than two, and `xhigh`
  measured *above* `max` once rather than equal to it.
- **Assigning `xhigh` to any class from one data point on a trivial prompt.** The one measurement
  taken contradicts the doc claim it mirrors `max`; adopting it without a second, harder-prompt
  measurement would repeat the exact mistake this ADR exists to correct.
- **Per-agent `reasoning_effort` opinions instead of class rows** — ADR 0069 §3.3's drift this
  table exists to prevent.
- **A shared class-C setting for both `infrastructure.py` calls** — the three-tier stakes gap
  between a narration call and a real cloud-mutation-command call is too large to leave merged.

## Consequences

- `agent_core/models/client.py`'s `LLMConfig` gains a `reasoning_effort: Optional[str]` field;
  `cli_config.py::load_config` resolves it with the same `_first()` priority chain as `max_tokens`;
  `_call_fireworks` sends it conditionally, the same way `top_p`/`top_k` are sent today. (Task
  file, not this ADR — Mode A writes no code.)
- `config/local.json`'s `llm.agents` block gains the `reasoning_effort` column across its
  existing rows, a new `infrastructure_propose`-style key for class C′, and rows for the seven
  newly-classified agents.
- If GLM-5.3 is ever swapped for a different model, this table's `reasoning_effort` values do not
  carry over — they were measured against this model specifically and the "unset ≠ max" and
  "none is rejected" findings may not generalize.
