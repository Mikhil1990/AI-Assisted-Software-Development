# Spec Plan: `reasoning_effort` joins the workload-class table

**Status:** `decisions closed 2026-09-18; ready to schedule`
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** not yet in [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) — a small
cross-cutting infra fix, add on next catalog touch. **Stream:** `agent-context`
**Depends on:** nothing. Amends [ADR 0116](../../../../decisions/0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)'s
table in place; every other class-table ADR (0118, 0119, 0121, 0122) is unaffected.
**Governing ADR:** [0156](../../../../decisions/0156-reasoning-effort-joins-the-workload-class-table-measured-not-assumed.md)
(read in full before any task — it carries the live measurement everything below is built from).

---

## Why this spec exists

Every Fireworks call omits `reasoning_effort`, which ADR 0122 already found expensive once
(`change_impact` returning empty content at `max_tokens=4000`, 3/3 runs, fixed by raising the
ceiling rather than touching this lever). ADR 0156 measured the real behavior of `glm-5p3-flash`
and `deepseek-v4p1-flash` against live calls (documentation on this was self-contradictory and, on
one point, flatly wrong) and decided a value per workload class, one call-site split
(`infrastructure.py`'s narration vs. cloud-mutation-propose calls), and classification for seven
agents ADR 0116 had left out of the table. This spec is the implementation of that decision —
config and client plumbing only, no product behavior changes beyond what each call spends on
reasoning.

**Evidence gathered 2026-09-18 (full detail in ADR 0156):**

| Claim | Signal |
|---|---|
| GLM-5.3 rejects `reasoning_effort="none"` outright | Live call, HTTP 400: `"GLM-5.3 is a thinking-only model; disabling thinking (reasoning_effort='none') is not supported."` |
| `low`/`medium`/`high` are one cheap tier for GLM-5.3, `max` is the expensive tier, the unset default sits *between* them | Two live-measured prompts, `usage.completion_tokens_details.reasoning_tokens`: trivial prompt gave 0/0/0/16/24(unset); harder prompt gave 3(low)/19(high)/150(max)/49(unset) |
| `xhigh` is not equivalent to `max` | Live call: `xhigh` gave 71 reasoning tokens vs. `max`'s 16 on the same trivial prompt — the reverse of the doc claim this session started from |
| DeepSeek V4.1 Flash accepts `reasoning_effort` with a real but mild effect | Live calls: 45/72/61/82 reasoning tokens across low/high/max/unset on the harder prompt |
| `max_tokens` ceilings from ADR 0122 stay regardless | ADR 0116's own class-D row already treats a ceiling as "insurance, not spend"; lower reasoning spend only makes truncation less likely |
| `agent_core/cli_config.py:115-122` already resolves `max_tokens` via `_first(env-suffixed, agent_data, global-env, default)` | Read in full during this Mode A session |
| `infrastructure.py` has two calls three stakes-tiers apart sharing one config entry | `agents/infrastructure.py:129` (narration) vs. `:157` (cloud-mutation-command propose) |

## Verified Decisions

*(struck from any future "Decisions Required" table — restated here, not re-askable)*

- **VD1 — Granularity.** `reasoning_effort` is a column on the existing workload-class table,
  resolved the same way as `max_tokens`/`temperature`. No per-agent or per-call-site tuning except
  VD2. (ADR 0156, ADR 0069 §3.3.)
- **VD2 — `infrastructure.py` splits into class C and class C′.** The propose call (`:157`)
  gets its own config key so it can carry `max` while the narration call (`:129`) stays in class C
  at `low`.
- **VD3 — Seven agents join the table**, closing ADR 0116 §3's deferred item:
  `onboarding_interview`, `repo_profile_deriver`, `connector_remediation` → class D (`high`);
  `connector_escalation`, `enum_answer_match`, `critical_field_clarification` → class C (`low`).
- **VD4 — Values, per class:** A → `high`; A′ (`change_impact`) → `max`, unchanged; B → `low`;
  C → `low`; C′ (new) → `max`; D → `high`; E → not applicable (Claude Agent SDK engine, no
  Fireworks field). Process-wide default for any future unclassified agent → `high`.
- **VD5 — `max_tokens` ceilings are not reopened.** Every ceiling ADR 0122 set stays as-is.
- **VD6 — `xhigh` and `none` are not adopted anywhere.** `none` is a hard rejection on GLM-5.3;
  `xhigh` has one contradictory data point and no class is pinned to it in this round.

## Start here

One session, one group — no migration, three small task files, backend/config only:

| Step | File | What it does |
|---|---|---|
| 1 | [tasks/01](tasks/01-llmconfig-and-cli-config-plumbing.md) | `LLMConfig` gains `reasoning_effort`; `cli_config.py` resolves it; `_call_fireworks` sends it |
| 2 | [tasks/02](tasks/02-config-local-json-class-table.md) | `config/local.json`'s `llm.agents` block gets the column, the C′ split, and the seven new rows |
| 3 | [tasks/03](tasks/03-infrastructure-call-site-split.md) | `infrastructure.py`'s propose call resolves through its own config key |

**Test baseline:** record `uv run pytest` before task 01 — no prior implementation-log entry for
this spec exists yet.
