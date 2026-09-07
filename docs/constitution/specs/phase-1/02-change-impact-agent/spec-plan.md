# Spec Plan: Change Impact Analysis Agent

**Phase:** 1 — Change Impact Analysis
**Cases:** 1 (Automated PR Report), 2 (On-Demand IDE Check)
**Depends on:** [01-product-understanding-agent](../01-product-understanding-agent/spec-plan.md)
**Blocks:** [03-pr-impact-report](../03-pr-impact-report/spec-plan.md), Code Correction (Phase 3), Feature Build's self-check (Phase 2)
**Status:** `built` · `agent_core/agents/change_impact.py`

---

## Problem

Given a diff plus Product Understanding's context bundle, produce a blast-radius report a
reviewer will actually read: what downstream API and database surface is affected, how severe
it is, and what to do about it. The value is in tracing *dependencies the diff does not
mention* — the whole reason the PU context exists.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Prompt instructions that trace database/API dependencies using PU context | ✅ Built | `change_impact.py::DEFAULT_SYSTEM_PROMPT`. The packaged `agent_core/prompts/change_impact/` pair was **deleted 2026-09-07** — it was still written for a .NET/eShop repo and its `user_template.md` omitted `{{PAST_INCIDENTS}}`, so the shadowed default silently dropped incident context. One source now |
| 2 | Markdown report with fixed sections (summary, severity, API impact, schema impact, affected files, recommended actions) | ✅ Built | Section set inherited from Phase 0 D-15 |
| 3 | Call the model through the `LLMClient` protocol, never a concrete client | ✅ Built | [ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md); provider is config-only |
| 4 | Write the report to the context bus for downstream agents | ✅ Built | `ChangeImpactContext` on the `ContextBus` |
| 5 | Per-repo prompt override | ✅ Built | Repo-local prompt takes precedence over the packaged default |
| 6 | Deterministic score appended after the narrative | ✅ Built (2026-08-16) | See [05-deterministic-blast-radius-score](../05-deterministic-blast-radius-score/spec-plan.md) |
| 7 | Coverage/precision detection modes | ✅ Built (2026-08-16) | See [06-detection-mode-toggle](../06-detection-mode-toggle/spec-plan.md) |
| 8 | Native (in-session) path that reasons without a subprocess model call | ✅ Built (2026-08-12) | `claude_plugin/skills/change-impact/SKILL.md` + `agent-cli context` |

---

## Functional Behavior

Two execution paths, one contract:

| Path | How the reasoning happens | Used by |
|---|---|---|
| **Subprocess** (`agent-cli impact`) | Agent formats diff + PU context into the versioned prompt and calls `LLMClient` | CI, Model A action, Model B webhook, VS Code extension |
| **Native skill** (`/change-impact`) | `agent-cli context` emits diff + PU + incident context as JSON with **no** model call; the calling Claude Code session writes the report itself following `SKILL.md` | Interactive plugin use |

The native path exists because the subprocess path spawned a *second* `claude` process that
had none of the calling session's context — the rewrite removed a model call rather than
adding one.

---

## Contracts

**Input:** unified diff (truncated with an explicit notice past the context budget) +
`ProductUnderstandingContext`.
**Output:** Markdown report — LLM narrative first, then a fixed
`## Deterministic Blast-Radius Score` section that is never model-generated.

That split is load-bearing: `agent_core/eval_harness.py` strips the deterministic section
before diffing against saved-good fixtures, so the harness catches prompt drift only.

---

## Risks & Open Questions

- Large diffs exceed the context window — truncation is a blunt mitigation and can drop the
  actually-breaking hunk.
- Two reasoning paths (subprocess and native) can drift apart in behavior. `SKILL.md` and the
  in-module prompt state the same rules in two places with nothing enforcing agreement. **Halved
  2026-09-07:** the third copy — a packaged `prompts/change_impact/system.md` that shadowed the
  in-module default and had drifted to .NET-only — was deleted; two copies remain, not three.
- No CI eval gate — the harness is run on demand, not on every prompt edit.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Model-agnostic seam** | Depends on the `LLMClient` protocol only — an ADR is required to change this |
| **Deterministic/narrative split** | [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |
| **Anti-bloat** | Report sections are fixed; new sections need a reason, not a prompt tweak |

---

## Success Criteria

- [x] Report contains all required sections for a real breaking-change diff
- [x] Swapping provider via config alone changes no agent code
- [x] Eval harness replays a fixture case and diffs against a saved-good report
- [x] Deterministic section is byte-identical across repeat runs on the same diff

---

## Review Notes

Check that: the agent still takes `LLMClient` (the protocol), not a concrete client;
`format_deterministic_section()` output is appended *outside* any model call; the eval
harness's section-stripping still matches the exact heading the agent emits — a heading
rename silently breaks drift detection without failing a test.
