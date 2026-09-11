---
name: code-simplify
description: Behaviour-preserving code simplification for this repo, after Ponytail's "lazy senior dev" ladder — delete dead code, reuse the existing helper, prefer stdlib/native/installed deps, shrink — plus a folder-structure audit that proposes (never performs) moves. Never changes public contracts, seams, schemas or behaviour; never adds features, tests or dependencies. Modes: review (report, default) and apply. Use for "simplify code", "over-engineered", "dead code", "reduce code", "folder structure", or as step 1 of the maintenance loop.
---

# Code simplify — the best code is the code you can delete

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md).

Adapted from [Ponytail](https://github.com/DietrichGebert/ponytail): *lazy means efficient, not
careless.* Understand the code before you cut it. Trace the real flow end to end, then climb the
ladder. The smallest change in the wrong place is not a simplification, it is a second bug.

**Modes:**
- **`review` (default):** a report only.
- **`apply`:** edits, but only when the invocation says `apply`.

## 0. Preconditions for `apply`

1. **Clean files only.** Touch only files that are unmodified in `git status --short` right now
   (ground rule 4). This is what makes reverting your own edit safe.
2. **Record the baseline:**
   `uv sync --extra dev --extra monitoring && uv run pytest -q 2>&1 | tail -3`.
   Write down the passed count and the names of any tests already failing. Afterwards, no *new*
   test may fail.
3. **Cap the run:** one package or directory, or today's diff, and at most ~200 changed lines.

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

## 4. Folder-structure audit — always report-only

A move changes an import path. ADR 0088 allows a split only if the old path still resolves (via
re-exports) and `map/` moves with the files. So this skill **proposes** structure changes; a human
approves them and `/tech-change` does them.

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

## 5. Apply loop (`apply` mode)

1. Edit one file.
2. Run its nearest tests: `uv run pytest -q tests/<area>`.
3. Next file.
4. After all files, run the full suite. If anything under `agent_monitoring/frontend/` changed, also
   run `cd agent_monitoring/frontend && npm run build && npm test`. If `agent_core/agents/` changed,
   run `python3 scripts/render_agent_rules.py --check`.

**On any new failure:** revert that file with `git checkout -- <file>`, which is safe because it was
clean at the start. Report the finding as `reverted: <why>`. Don't debug your way forward; a
simplification that needs debugging wasn't one.

## 6. Verify and report

- `git diff --stat`: net-negative lines, and only in-scope files.
- Full pytest: passed ≥ the baseline, no new failures.
- A removed or renamed symbol that some doc names goes in the hand-off for `code-docs-align`.

```
## code-simplify (<review|apply>) — YYYY-MM-DD — scope: <scope>
Baseline: <N passed> → after: <N passed> (new failures: none | <names>)
<tagged findings, largest impact first>
Structure proposals: <current → proposed · signal · importers · needs user approval>
net: −<N> lines (applied) / −<M> possible
### Hand-off
changed: <files> · symbols removed/renamed (for docs): <list> · open: <#>
```
