# Implementation Map — the graph in text form

`../product-rules.md` says what the rules are. **This folder says how the system is actually
wired**: which files a feature is made of, which module may import which, what flows through a
run, what shape the data has, and what the outside surfaces are.

Read it as a graph. Every file below is a set of **edge tables** — one row is one edge — so a
question like *"if I touch `codebase_map.py`, what breaks?"* is answered by joining rows, not by
grepping.

| File | Edge type it stores | Answers |
|---|---|---|
| [01-feature-map.md](01-feature-map.md) | feature → entrypoint → files → docs → tests | "What is this feature made of?" / "This file belongs to what?" |
| [02-module-graph.md](02-module-graph.md) | module → module (allowed imports), node fan-in | "May A import B?" / "How many things depend on this?" |
| [03-runtime-flows.md](03-runtime-flows.md) | step → step (call chains, numbered) | "What actually happens when I run this?" |
| [04-data-contracts.md](04-data-contracts.md) | producer → field → consumer; table → column | "Who writes this field, who reads it?" |
| [05-surface-map.md](05-surface-map.md) | external surface → internal function | "What is public?" / "What does this env var change?" |

## How to use it

- **Impact question** → [02](02-module-graph.md) fan-in table, then [01](01-feature-map.md) to see which features contain the file, then [04](04-data-contracts.md) if a contract is involved.
- **"Where do I add X?"** → [01](01-feature-map.md) to find the owning feature, then [05](05-surface-map.md) for the surface it must be exposed on.
- **Debugging a run** → [03](03-runtime-flows.md), which numbers each step to a real function.
- **Pictures** live in [docs/diagrams/](../../../diagrams/README.md) as `.mmd` sources — this folder is deliberately text so it can be diffed and sliced.

## Provenance and staleness

Hand-derived from the code on **2026-08-22** (line numbers omitted on purpose — they rot; symbol
names don't). The live structural graph (`codebase-memory-mcp` → `codebase-map.json`) is always
the more current authority: this map is the *curated* view, holding the judgment the raw graph
can't express — which edges are seams, which are incidental, what a cluster of files means.

**Refresh a row when** you add a CLI subcommand, an API route, a `ContextBus` field, a DB column,
an agent, a skill, an adapter, or an env var. That set of triggers is exactly the Ask-First list
in [../guardrails.md](../guardrails.md) — if a change needed an ask, it needs a map edit.
