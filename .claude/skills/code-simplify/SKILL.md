---
name: code-simplify
description: Analysis of over-engineering in this repo's code, after Ponytail's "lazy senior dev" ladder — dead code, a reusable existing helper, stdlib/native/installed deps, a shrinkable form — plus a folder-structure audit. Analysis only — writes a report and a ledger line per area to .audit-reports/, never edits code. Never proposes changing public contracts, seams, schemas or behaviour; never proposes adding features, tests or dependencies. Use for "simplify code", "over-engineered", "dead code", "reduce code", "folder structure", or as step 1 of the maintenance loop.
---

# Code simplify — the best code is the code you can delete

**First:** read the *Ground rules* in [../README.md](../README.md) — rule 2 (analysis only; this
skill has no `apply` mode and no review-only variant — that mode never existed), rule 11 (CONFIRMED / PLAUSIBLE — written for exactly
this skill: a wrong delete proposal is the most expensive thing the loop can produce) and rule 12
(**cap: ~12 source files, or one package**; name the rest under *Left unexamined*). The report at
`.audit-reports/code-simplify/<date>-<scope>.md` names every cut, for a later `/tech-change` session
(or a human) to actually make.

Adapted from [Ponytail](https://github.com/DietrichGebert/ponytail): *lazy means efficient, not
careless.* Understand the code before proposing a cut. Trace the real flow end to end, then climb
the ladder. The smallest change in the wrong place is not a simplification, it is a second bug —
that risk is exactly why this skill never applies its own findings.

## 1. The ladder — stop at the first rung that holds

1. **Does it need to exist?** Dead code, unused parameters, flags or config, speculative branches,
   commented-out code, a wrapper that only forwards: delete it (but prove it is dead first, §3).
2. **Does this repo already have it?** Reuse the canonical helper, don't write a second one (N10):

   | Need | Use |
   |---|---|
   | storage | the `agent_monitoring.db` router, never `db_sqlite`/`db_postgres` directly (N5) |
   | secrets | `agent_core/secrets.py::SecretResolver` |
   | LLM calls | the `LLMClient` protocol, `agent_core/models/client.py` |
   | target-repo commands | `agent_core/sandbox.py::run_test_command` |
   | patch + HITL gate | `agent_core/agents/code_correction.py::apply_and_propose_patch` |
   | calls to the hosted API | `agent_core/hosted_client.py` (e.g. `post_job`) |
   | webhook enqueue | `cloud_deployment/agent_serverless/adapters/_webhook_queue.py::enqueue_webhook_job` |
   | per-repo serialisation | `agent_core/orchestrator.py::RepoLock` |
   | route helpers | `agent_monitoring/api/_helpers.py` |

3. **Does the stdlib do it?** `pathlib`, `json`, `dataclasses`, `functools`, `itertools`,
   `contextlib`, `subprocess.run`, `datetime`/`zoneinfo`, `urllib.parse`, `shlex`, `textwrap`.
4. **Does the platform do it natively?**
   - Python builtins: comprehensions, `any`/`all`, `sum`, `sorted(key=)`, f-strings.
   - SPA: `fetch`, `URLSearchParams`, `Intl`, `<dialog>`, CSS instead of JS state.
5. **Does an installed dependency cover it?** Check `pyproject.toml` or
   `agent_monitoring/frontend/package.json` first. Never add a dependency (K2).
6. **Can it be one readable line?** Then make it one line.
7. **Otherwise leave it.** What is there is often already the minimum.

**Tags, one finding per line:**
`<file>:<line> <tag> <what>. <replacement>. (−N lines)`

| Tag | Meaning |
|---|---|
| `delete` | dead or speculative code |
| `reuse` | re-implements an existing repo helper |
| `stdlib` | re-implements the standard library |
| `native` | re-implements a platform feature |
| `yagni` | a one-implementation abstraction, a config knob nobody sets, a one-method class, a one-product factory |
| `shrink` | the same logic in fewer lines |

End with `net: −N lines possible`, or `Lean already. Ship.`

## 2. Never simplify away — lazy, not negligent

- **Trust boundaries:** webhook signature checks, OIDC/auth, `org_id` scoping, admin-role gates
  (ADR 0045), size bounds (413s).
- **Fail-closed guards:** `packet_admission.py::require_admitted_packet`, approval gates (A14, N8),
  `TenantRegistryError`.
- **Data-loss protection:** the JSONL write before the DB write (ADR 0009, N6), spools, `RepoLock`.
- **Security:** `git_redaction`, secrets never logged, sandbox limits (K10).
- **Error handling that surfaces a failure.** `except: pass` is not a simpler `except: log`.
- **The deterministic-score / LLM-narrative split** (ADR 0006).
- **Duplication that is a contract:**
  - `db_sqlite.py` ↔ `db_postgres.py` mirror each other by design (ADR 0007, S5). Never merge or
    dedupe across them.
  - the three cloud connect flows stay three (ADR 0088 §3, ADR 0082).
  - the per-cloud adapters stay thin copies over one handler.
- **Out of scope entirely:**
  - seam files (K1; the list is in `.claude/skills/tech-change/SKILL.md`).
  - generated blocks and migrations. Migrations are history: never edit one.
  - tests (don't add, don't delete — K7) and prompts under `agent_core/prompts/` (K9).
  - `SKILL.md` and `plugin.json` (K4, K5).
  - public import paths, CLI flags, JSON output shapes and routes (K3).

## 3. Proving code is dead — this repo has many non-import callers

Zero hits for `import X` proves nothing. Before you delete a symbol, search all of these:

- `grep -rn '<name>' agent_core agent_monitoring cloud_deployment claude_plugin vscode_extension scripts tests config`
- **CLI dispatch:** `set_defaults(func=cmd_…)` in `agent_core/cli/_main.py`.
- **Route handlers:** FastAPI decorators inside `create_app`. They have no callers by design.
- **String dispatch:** registries (`agent_core/agents/registry.py`), job-type maps in
  `orchestrator.py`, `_ADAPTERS`-style dicts, `getattr`.
- **Plugin skills** shell out to `agent-cli <subcommand>` (`claude_plugin/skills/*/SKILL.md`).
- **The SPA** calls `/api/...` from `agent_monitoring/frontend/src/api.ts`.
- **Tests reach private names**, and `__init__.py` re-exports them. That is public surface
  (ADR 0088 §1).

With the graph, add `trace_path(name, mode=calls)` and `search_code(name, mode="compact", limit=10)`.
**If any doubt remains, report it; don't delete it.**

## 4. Folder-structure audit

A move changes an import path. ADR 0088 allows a split only if the old path still resolves (via
re-exports) and `map/` moves with the files. This skill only **proposes** structure changes, same as
every other finding in this run; a human approves them and `/tech-change` does them.

**Signals:**

```bash
# files past the ~1,000-line pain line (ADR 0088 exempts db_sqlite.py / db_postgres.py)
git ls-files 'agent_core/*.py' 'agent_monitoring/*.py' 'agent_monitoring/frontend/src/*.tsx' \
  | grep -v migrations | xargs wc -l | sort -n | tail -12
# flat directories with prefix clusters: 3+ siblings sharing a prefix are package candidates
ls agent_core/*.py | sed 's#.*/##; s#_.*##' | sort | uniq -c | sort -rn | awk '$1>=3'
```

**Also look for:**
- a package holding one module.
- an `__init__.py` that only re-exports one name.
- `utils.py`, `helpers.py` or `common.py` grab-bags.
- a module with no importers. That is rung 1 (delete), not a move.
- nesting with one file per level.

**Each proposal gives:**
- current layout → proposed layout.
- the signal that triggered it.
- the importer count.
- the ADR 0088 conditions: which old paths must be re-exported, which `map/` rows move.
- `needs user approval`.

Propose a move only when it cuts files, lines or lookup cost. Taste is not a reason.

## Ledger

Before picking scope, `tail -20 .audit-reports/code-simplify/ledger.md`. After writing the report, append
one line per area reviewed. The seven columns, the append-only rule and the `ok` / `watch` / `act`
verdicts are specified once in [../README.md](../README.md) *The ledger* — here an **area** is
**a source file or package path**, and `act` means at least one cut is proposed for it.

The ledger is history, not a to-do list: a file that comes back `act` run after run is carrying a cut nobody makes — say so in the
report rather than re-listing the same finding as if it were new. A file last seen `ok` and
unchanged since needs no second look.

## 5. Report

Record the current test count for context only — this run will not change it:
`uv sync --extra dev --extra monitoring && uv run pytest -q 2>&1 | tail -3` (read-only; never act on
a failure here beyond noting it).

A removed or renamed symbol you're proposing goes in the hand-off for `code-docs-align` too, since
whoever applies it will need to update the doc row as well.

Write this to `.audit-reports/code-simplify/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if needed) and
print it to chat:

```
## code-simplify — YYYY-MM-DD — scope: <scope>
Baseline: <N passed>
<tagged findings, largest impact first — each marked CONFIRMED or PLAUSIBLE (rule 11); a `delete`
 that is not CONFIRMED by §3 stays a `watch` line, never a proposed cut>
Structure proposals: <current → proposed · signal · importers · needs user approval>
Left unexamined: <files in scope past this run's cap — why> (rule 12)
net if applied: −<N> lines possible
### Ledger lines appended
<the exact lines written to .audit-reports/code-simplify/ledger.md>
### Hand-off
would change: <files, once a follow-up /tech-change session applies this> · symbols removed/renamed (for docs): <list> · open: <#>
```
