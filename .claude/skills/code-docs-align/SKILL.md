---
name: code-docs-align
description: Check the docs against the code, code → docs — map/ rows (feature map, module graph, runtime flows, data contracts, surface map), per-agent block docs, CLI subcommands, API routes, migrations, env vars, and doc references to files or symbols that no longer exist. Edits docs only, never code. Use for "code docs alignment", "do the docs match the code", "update map/", "check docs after a refactor", or as step 2 of the maintenance loop.
---

# Code ↔ docs alignment — code decides what is wired, docs decide what is intended

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md). Default scope
`today`: the source files changed today.

## Which side wins

| Disagreement | Truth | Action |
|---|---|---|
| A doc describes wiring the code no longer has: path, function, route, CLI flag, table, env var, flow step | code | fix the doc |
| Code has a surface or contract that no doc mentions | code | add the row to its one home in `map/`, nowhere else |
| Code does something an ADR, spec or guardrail forbids | the decision | **report it as a code finding.** Never edit a doc to bless a violation. |
| A doc promises behaviour the code only partly has | neither | report it. The status legend is ⚠️. |

## 1. Mechanical signals

```bash
python3 .claude/skills/_shared/repo_audit.py surface refs mirror
python3 .claude/skills/_shared/repo_audit.py bridge <each changed source file>
```

- `surface`: CLI subcommands and `/api` and `/ui` routes that are absent from `map/05-surface-map.md`.
- `refs`: backticked `path` or `path::symbol` in current-truth docs that no longer resolve.
- `mirror`: store functions missing from one of `db_sqlite.py`, `db_postgres.py` or `db.py`
  (S5, ADR 0007). Report it; it is a code finding.
- `bridge`: the doc sections bound to the file. **That list is your reconcile set** (A4). If it says
  the bridge DB is missing, run `python3 scripts/hooks/docs_bridge_refresh.py` and retry.

## 2. What changed → which doc to check

| Change in code | Doc home |
|---|---|
| module or file added, renamed or deleted | `map/01-feature-map.md` (feature → file) and `map/02-module-graph.md` (edges, fan-in) |
| import edge between packages added or removed | `map/02-module-graph.md` |
| `ContextBus` field, DB table or column (new migration), `patch_data`, CLI JSON output shape, packet type | `map/04-data-contracts.md`, the producer/consumer row |
| CLI subcommand or flag, `/api/*` or `/ui/*` route, env var, `SKILL.md`, `plugin.json` | `map/05-surface-map.md` |
| step order in a pipeline, job or webhook flow | `map/03-runtime-flows.md`. Update `architecture/06` **only** if the scenario's story changed (ADR 0066 §3). |
| an agent's inputs, outputs or behaviour (`agent_core/agents/*`) | `docs/architecture/blocks/<agent>.md` |
| `SHARED_RULES` in an agent | the generated SKILL.md block: run `python3 scripts/render_agent_rules.py --check` |
| a seam file (the table in `.claude/skills/tech-change/SKILL.md`) | an ADR must cover the change. If none does, report it. |

**Gathering the code side cheaply:**
- **Graph:** `search_graph(query, limit=15)`, `get_code_snippet(qn)`, `trace_path(name, mode=calls)`.
- **No graph:**
  - `git diff $BASE -- <file>`
  - `grep -n '^def \|^class \|^async def ' <file>`
  - `grep -rn '<symbol>' --include=*.py agent_core agent_monitoring`
- **Latest migration:** `ls agent_monitoring/migrations/versions | sort | tail -2`. Compare it to the
  newest table in `map/04`.
- **Env vars:**
  ```bash
  grep -rhoE '(environ(\.get)?\(|getenv\()\s*"[A-Z][A-Z0-9_]+"' agent_core agent_monitoring \
    | grep -oE '"[A-Z0-9_]+"' | sort -u
  ```
  Each var should appear in `map/05`, `config/` or `docs/architecture/07-deployment-view.md`.

## 3. Edit rules

- **Edit the one home.** If another doc restates the same fact, replace that copy with a link. Do not
  update two copies.
- **`map/` files are tables with a fixed row format.** Read the file's header and two existing rows
  before adding one, and match them exactly.
- **Change the wrong cell, not the paragraph.** Keep edits minimal.
- **`map/` records only what is wired.** Unbuilt intent belongs in specs or `vision/`.
- **Never edit** code, tests, ADR decisions, ledger entries, or a spec's *Verified Decisions*.
- **A large backlog is normal** (the repo carries debt). Fix what is in scope, and list the
  out-of-scope counts in the report without fixing them.

## 4. Verify

- `repo_audit.py surface refs`: every in-scope finding is either gone or explained in the report.
- `python3 scripts/spec_status_rollup.py --check` exits 0.
- `git diff --name-only` lists only `.md` files.

## 5. Report

```
## code-docs-align — YYYY-MM-DD — scope: <scope>
Signals: surface <before→after> · refs <before→after> · mirror <n>
| # | Code (file:line) | Doc (file:line) | Drift | Action (fixed / reported: code finding / needs ADR) |
Out of scope, not touched: <counts per check>
Unverified: <item — why>
### Hand-off
changed: <files> · open: <# reported>
```
