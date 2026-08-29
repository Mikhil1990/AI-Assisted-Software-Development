# Spec Plan: Local Script Runner (`run_check.py`)

**Status:** `built` · **superseded** by `agent-cli`; the Fireworks-specific client was replaced by the `LLMClient` seam

**Phase:** 0 — Bootstrapping  
**itemList:** #2 (LLM Provider), #12 (Report sections), #13 (GitHub secrets)  
**Depends on:** Specs 02, 03 (map + constitution in guinea pig fork)  
**Blocks:** Spec 06 (CI), Phase 1 Case 1 & 2

---

## Implementation Status (reviewed 2026-08-23)

**✅ Delivered, then substantially superseded.** This spec's pipeline is exactly what the
platform still does; almost every *mechanism* it names has since been replaced by a more
general one. Read it as the origin of the design, not as a description of today's code.

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Diff → PU → CIA → Markdown pipeline | ✅ Built | The pipeline shape survived intact |
| 2 | Standalone `run_check.py` in the guinea pig fork | ✅ Superseded | Became the installable `agent-platform` package and `agent-cli` — no script copied into the fork |
| 3 | `pu_context.py` module | ✅ Superseded | `agent_core/agents/product_understanding.py` — [phase-1/01](../../phase-1/01-product-understanding-agent/spec-plan.md) |
| 4 | Deterministic PU with no LLM call (D-15 era design) | ✅ Built | Still true, and now the basis of the native-skill path (`agent-cli context`) |
| 5 | Report sections: summary, severity, API impact, schema impact, affected files, actions | ✅ Built | The section set is unchanged |
| 6 | `--dry-run` with no LLM spend | ✅ Built | Present on every agent command |
| 7 | **Fireworks-specific client** (D-11/D-12/D-13) | ✅ Superseded | Provider is now config-only behind the `LLMClient` protocol ([ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)); the **default engine is the Claude Agent SDK**, with Fireworks/OpenAI/Anthropic available via `AGENT_LLM_PROVIDER`. Per-agent overrides added 2026-08-16 |
| 8 | Config at `config/local.json`, key never committed (D-14) | ✅ Built | Still the resolution path, now via `agent_core/cli_config.py::load_config` |
| 9 | Diff truncation for large PRs | ✅ Built | Still a blunt mitigation |
| 10 | Prompts versioned in the meta-repo | ✅ Built | `agent_core/prompts/*/system.md`, with per-repo override support |

---

## Problem

Phase 0 needs a standalone script in the **guinea pig fork** that orchestrates:

1. Git diff collection
2. **Product Understanding Agent** — scoped context from `codebase-map.json` + `constitution/product/product-rules.md`
3. **Change Impact Analysis Agent** — LLM blast-radius report using diff + PU context
4. Markdown output to stdout (CI posts to PR in Spec 06)

---

## Existing System Fit

| Artifact | Location |
|----------|----------|
| LLM config | Meta-repo `config/local.json` (gitignored) — copied or env-injected in CI |
| Agent prompts | Meta-repo `agents/prompts/` (versioned) |
| Runner script | Guinea pig fork root: `run_check.py` |
| Graph memory | Guinea pig `codebase-map.json` + `constitution/product/` |

Config loader reads `config/local.json` locally; CI uses env vars (Spec 06).

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-11 | LLM provider: **Fireworks API** | User | 2026-06-13 |
| D-12 | Model: `accounts/fireworks/models/qwen3p7-plus` | User | 2026-06-13 |
| D-13 | API URL: `https://api.fireworks.ai/inference/v1/chat/completions` | User | 2026-06-13 |
| D-14 | Config file: `config/local.json` (gitignored); `config/config.example.json` committed | User | 2026-06-13 |
| D-15 | Report sections (itemList #12): Downstream API, DB/Schema, Severity score | User | 2026-06-13 |

---

## Functional Behavior

### CLI

```bash
python run_check.py                    # PR mode: diff vs origin/main
python run_check.py --local            # Case 2: diff vs HEAD (uncommitted + last commit)
python run_check.py --base main        # explicit base branch
python run_check.py --dry-run          # print payloads, no LLM call
```

Exit codes: `0` success, `1` config/diff error, `2` LLM failure.

### Pipeline

```
git diff → modified paths
    → PU Agent: query codebase-map.json (2-hop edges) + product-rules excerpts
    → CIA Agent: Fireworks chat completion → Markdown report
    → stdout
```

### PU Agent (Phase 0 — deterministic, no LLM)

Input: list of modified file paths from diff  
Output JSON bundle:

```json
{
  "modified_files": ["src/Catalog.API/Model/CatalogItem.cs"],
  "related_files": ["..."],
  "edges": [{"from": "...", "to": "...", "type": "imports"}],
  "endpoints": [{"path": "/api/catalog/items/{id}", "handler_file": "..."}],
  "entities": [{"name": "CatalogItem", "file": "...", "fields": ["Price", "Name"]}],
  "rules": ["excerpt from product-rules matching paths"]
}
```

Implementation: Python module `pu_context.py` in guinea pig fork (≤2 files total with runner).

### Change Impact Agent (LLM via Fireworks)

Uses `requests` POST to Fireworks API (same shape as user-provided example):

| Field | Value |
|-------|--------|
| `model` | from config |
| `max_tokens` | 4000 |
| `temperature` | 0.6 |
| `messages` | system (CIA prompt) + user (diff + PU JSON) |

Prompt files:

- `agents/prompts/product-understanding-system.md` — Phase 0 PU is mostly code; prompt reserved for Phase 1 enrichment
- `agents/prompts/change-impact-system.md` — blast-radius instructions
- `agents/prompts/change-impact-user-template.md` — `{{DIFF}}`, `{{PU_CONTEXT}}` placeholders

### Markdown report structure (D-15)

Required sections:

1. **Summary** — 2–3 sentences
2. **Severity** — 🔴 High / 🟡 Medium / 🟢 Low with one-line rationale
3. **Downstream API Impact** — routes/handlers affected
4. **Database / Schema Impact** — entities, migrations, EF models
5. **Affected Files** — bullet list from graph traversal
6. **Recommended Actions** — tests/reviewers to involve

Optional in Phase 0: Code quality/lints (deferred).

---

## API Contract

### Fireworks request (internal)

```python
POST https://api.fireworks.ai/inference/v1/chat/completions
Authorization: Bearer $FIREWORKS_API_KEY
Content-Type: application/json

{
  "model": "accounts/fireworks/models/qwen3p7-plus",
  "max_tokens": 4000,
  "temperature": 0.6,
  "messages": [
    {"role": "system", "content": "<CIA system prompt>"},
    {"role": "user", "content": "<diff + PU context>"}
  ]
}
```

Response: parse `choices[0].message.content` as Markdown.

### Config resolution order

1. Env: `FIREWORKS_API_KEY`, `FIREWORKS_MODEL`, `FIREWORKS_API_URL`
2. File: `config/local.json` (local dev — path relative to meta-repo or `RUN_CHECK_CONFIG` env)
3. Fail fast if no API key

---

## Infra/Operational Requirements

- Python 3.10+ in guinea pig fork (script only — eShop remains .NET)
- `requests` dependency in `requirements-run-check.txt` (guinea pig fork)
- No Fireworks key in git — ever

---

## Risks

- Large diffs exceed context window — truncate diff to 50k chars with notice in report
- Meta-repo prompts not found when script runs only in guinea pig — copy prompts at bootstrap or use `AGENTS_REPO` env pointing to meta-repo clone

---

## Implementation Plan

1. [`tasks/01-config-and-prompts.md`](tasks/01-config-and-prompts.md)
2. [`tasks/02-pu-context-module.md`](tasks/02-pu-context-module.md)
3. [`tasks/03-run-check-script.md`](tasks/03-run-check-script.md)
4. [`tasks/04-local-smoke-test.md`](tasks/04-local-smoke-test.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Simplicity** | Single script + one PU module; synchronous pipeline |
| **Anti-bloat** | ≤5 new files in guinea pig fork for Phase 0 runner |
| **Execution Enforcement** | Dry-run mode for verification without API spend |

---

## Success Criteria

- [ ] `python run_check.py --dry-run` prints diff paths + PU JSON, exit 0
- [ ] `python run_check.py --local` against victim branch produces Markdown with all 6 sections
- [ ] API key loaded from `config/local.json` locally, never committed
- [ ] Fireworks call succeeds with qwen3p7-plus model
