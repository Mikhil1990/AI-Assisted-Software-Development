---
name: code-docs-align
description: Check the docs against the code, code → docs — map/ rows (feature map, module graph, runtime flows, data contracts, surface map), per-agent block docs, CLI subcommands, API routes, migrations, env vars, and doc references to files or symbols that no longer exist. Analysis only — writes a report and a ledger line per area to .audit-reports/, never edits code or docs. Use for "code docs alignment", "do the docs match the code", "update map/", "check docs after a refactor", or as step 4 of the maintenance loop.
---

# Code ↔ docs alignment — code decides what is wired, docs decide what is intended

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md) — rule 2
(analysis only, code and docs alike), rule 11 (CONFIRMED / PLAUSIBLE) and rule 12 (**cap: ~12 source
files, or one package**; name the rest under *Left unexamined*) bind this run. The report at
`.audit-reports/code-docs-align/<date>-<scope>.md` lists every doc row that should change, for a
later `/tech-change` session to actually change.

Default scope `today`: the source files changed today. Read `code-simplify`'s report for the same
`BASE` first (step 1): don't propose a doc row for a wiring detail it already flagged for removal.

## Which side wins (in the report — this skill still only writes to `.audit-reports/`)

| Disagreement | Truth | Report as |
|---|---|---|
| A doc describes wiring the code no longer has: path, function, route, CLI flag, table, env var, flow step | code | doc fix needed |
| Code has a surface or contract that no doc mentions | code | a new row to add to its one home in `map/`, nowhere else |
| Code does something an ADR, spec or guardrail forbids | the decision | **a code finding.** Never propose editing a doc to bless a violation. |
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

## 3. Reporting rules

- **Name the one home.** If another doc restates the same fact, say so and name the one-line link
  that should replace the restated copy — don't describe two separate fixes for the same fact.
- **`map/` files are tables with a fixed row format.** Read the file's header and two existing rows
  before proposing one, and give the proposed row in that exact format.
- **Name the wrong cell, not the paragraph.** Keep the proposed diff minimal.
- **`map/` records only what is wired.** Unbuilt intent belongs in specs or `vision/` — don't propose
  adding it to `map/`.
- **Never propose editing** code, tests, ADR decisions, ledger entries, or a spec's *Verified
  Decisions* — those are findings for a different lane, not a doc row to change here.
- **A large backlog is normal** (the repo carries debt). Report everything in scope, and list the
  out-of-scope counts without analyzing them.

## 4. Signals to include in the report

- `repo_audit.py surface refs`: every in-scope finding, with whether it's still open.
- `python3 scripts/spec_status_rollup.py --check` exit code.
- These are read-only checks. Nothing is run that would edit a file (no `--write`, no `git checkout`).

## Ledger

Before picking scope, `tail -20 .audit-reports/code-docs-align/ledger.md`. After writing the report, append
one line per area reviewed. The seven columns, the append-only rule and the `ok` / `watch` / `act`
verdicts are specified once in [../README.md](../README.md) *The ledger* — here an **area** is
**a source file, keyed by its path** (its doc home belongs in the report, not the ledger), and `act` means at least one doc row is out of step with it.

The ledger is history, not a to-do list: a source file that keeps coming back `act` means its doc home is being left behind every time
it changes — that pattern is worth reporting on its own. A file last seen `ok` and unchanged since
needs no second look.

## 5. Report

Write this to `.audit-reports/code-docs-align/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if needed)
and print it to chat:

```
## code-docs-align — YYYY-MM-DD — scope: <scope>
Signals: surface <n> · refs <n> · mirror <n> · rollup --check <exit>
| # | Code (file:line) | Doc (file:line) | Drift | Proposed doc fix (reported: code finding / needs ADR) | CONFIRMED/PLAUSIBLE |
Out of scope, not analyzed: <counts per check>
Left unexamined: <files in scope past this run's cap — why> (rule 12)
Unverified: <item — why>
### Ledger lines appended
<the exact lines written to .audit-reports/code-docs-align/ledger.md>
### Hand-off
would change: <files, if a follow-up /tech-change session applies this> · open: <# reported>
```
