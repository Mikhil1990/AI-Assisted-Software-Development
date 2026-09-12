# 0069. Agent LLM routing is per workload class; Fireworks serves everything but code generation

**Status:** Superseded by [0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)
**Date:** 2026-09-01

## Context

[ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) made the provider a seam and recorded,
as an open consequence, that *"per-agent model choice … is structurally supported and **not built** —
`AGENT_LLM_PROVIDER` is one process-wide setting."* That consequence is now stale:
`agent_core/cli_config.py::load_config(repo_root, agent=<name>)` resolves a per-agent override
(`llm.agents.<name>` in `config/local.json`, or `AGENT_LLM_PROVIDER_<AGENT>` /
`AGENT_LLM_MODEL_<AGENT>`) on top of the process-wide default. The mechanism exists; **what was
missing was a decision about what to put in it.** Absent one, every agent inherits one setting, which
means either paying frontier prices to narrate a pre-computed drift list, or running blast-radius
analysis on a model chosen for cheapness.

Fourteen agent config keys are resolved through that path — `change_impact`, `product_understanding`,
`pr_review`, `audit`, `infra_audit`, `infrastructure`, `devops`, `sre`, `auto_persona_decision`,
`baseline_deriver`, `session_digest`, `feature_planning`, `code_correction`, `feature_build` — behind
which sit thirteen live `LLMClient.call(...)` sites. They are not one workload. Reading them against
the long-term component specs in [vision/components/](../vision/components/README.md) shows four
distinct shapes plus one exception:

- Several agents ask the model to **narrate a candidate set that Python already computed and capped**.
  `agents/audit.py`, `infra_audit.py`, and the Track C trio each say so in the prompt itself
  ("computed deterministically by comparing…"). The model is a writer there, not an analyst, and the
  cost is bounded by construction.
- A few ask for **genuine long-context reasoning over the repository** — Change Impact walks a diff
  capped at 50k chars plus the codebase map and produces the report that reaches the PR.
- Two must return **machine-parsed structure on a fail-closed path**: `infrastructure.py`'s
  `ChangeProposal.from_dict(_extract_json(raw))` and `cli.py`'s auto-persona ratification verdict.
  The global `temperature` default of 0.6 is wrong for both.
- Three **draft documents a human will ratify** — the five baseline section prompts
  ([ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)),
  the session digest, and the feature plan.
- Two **emit source code**: `feature_build` and `code_correction`.

## Decision

**Each agent's model is chosen by its workload class, not per agent; Fireworks serves every class
except code generation, which stays on the Claude Agent SDK.**

| Class | Agent keys | Model |
|---|---|---|
| **A — long-context repo reasoning** | `change_impact`, `product_understanding`, `pr_review`, `feature_planning` | `accounts/fireworks/models/glm-5p3` |
| **B — narrating bounded deterministic findings** | `audit`, `infra_audit`, `devops`, `sre` | `accounts/fireworks/models/deepseek-v4-flash-0731` |
| **C — structured output on a fail-closed path** | `infrastructure`, `auto_persona_decision` | `accounts/fireworks/models/qwen3p7-plus`, `temperature` 0.0–0.2, grammar mode |
| **D — document drafting for human ratification** | `baseline_deriver`, `session_digest` | `accounts/fireworks/models/qwen3p7-plus` |
| **E — code generation** | `feature_build`, `code_correction` | `claude-agent-sdk` (Claude Code / Cursor) |

The process-wide default stays `accounts/fireworks/models/qwen3p7-plus`, so an agent added without an
entry lands in class D rather than on the most expensive model.

Three things follow from the table and are part of the decision, not commentary on it:

1. **Class E is defined by *output*, not by difficulty.** An agent belongs there when what it returns
   is source code applied to a customer repository. `devops.py`'s pipeline-definition refinement is
   *not* class E — the definition is generated deterministically first and the model only refines
   config — so it stays class B with the rest of `devops`.
2. **Class C overrides temperature explicitly.** Both sites parse or gate on the response; inheriting
   0.6 makes an unparseable response a routine event on a path built to fail closed.
3. **The class table is the unit of change.** Re-tuning means moving an agent between classes or
   changing a class's model — not accumulating fourteen independent per-agent opinions, which is the
   drift this ADR exists to prevent.

Rejected: **one model for everything** (the status quo — forces the Class A/Class B trade-off
described above, in whichever direction the single setting happens to point); **Fireworks for code
generation too** (`kimi-k2p7-code` is capable, but the coding tool is deliberately interchangeable
per [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md), and moving
patch generation onto the metered path trades the one place a subscription already covers the cost
for the one place quality is least forgiving); **per-agent hand-tuning** (fourteen opinions nobody
maintains).

## Consequences

- **ADR 0005's open consequence is closed.** Per-agent model choice is now both structurally
  supported and decided. ADR 0005 is not superseded — its seam is exactly what makes this a config
  decision and zero lines of agent code.
- **`infrastructure` carries two workload classes under one config key** — a class-B narrative
  (`infrastructure.py:129`) and a class-C proposal (`infrastructure.py:157`). One model must serve
  both; `qwen3p7-plus` is the compromise. Splitting them means a second config key, which touches the
  config seam and therefore needs its own ADR (K1).
- **Cost concentrates in Change Impact.** It is the only class-A agent that runs on every PR, and
  class A is roughly 7× class B per token. Any budget conversation is really a conversation about
  that one agent.
- **Per-agent spend is not observable yet.** `UnifiedLLMClient` leaves `LLMUsage.cost_usd` as `None`
  — no rate table, by [ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §1
  — so this table cannot be validated against actual spend until one exists. Token counts *are*
  captured.
- **Model slugs are unverified against the live registry.** Only `qwen3p7-plus` is confirmed in use.
  The other four were read from Fireworks' published serverless pricing and must be resolved against
  `GET /v1/models` with a real key before being pinned in `config/local.json`.
- **Class C's grammar-mode requirement is a decision, not yet an implementation.** Both sites parse
  free text today (`_extract_json`, and the verdict prompt). Constraining them is a code change in a
  later `/tech-change` session.
- The eval harness still exercises only whichever provider is configured
  ([ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md)), so this table is a reasoned
  allocation, **not a measured one**. The [Agent Evaluation Engine](../vision/components/agent-evaluation-engine.md)'s
  *model effectiveness* capability is what would eventually test it; when it exists, its judge must
  never be the model that produced the output under review.
- Unbuilt vision components inherit the classes rather than re-deciding: Feedback Intelligence and
  eval scoring are class B (or cheaper — clustering is not writing), Constitution Management's rule
  extraction is class C, the Database / Backend-Architecture / Frontend-Architecture agents narrate
  deterministic analyzer output and are class B, and Agent Performance Reviews needs no LLM at all.
