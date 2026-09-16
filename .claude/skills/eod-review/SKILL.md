---
name: eod-review
description: End-of-day in-depth review of everything that changed today, committed and uncommitted — test and generated-view signals, guardrail violations (Never Do / unrecorded Ask First), correctness, tenant-isolation and auth bugs, both-backend store parity, migrations, over-engineering and docs alignment — ending in a ranked findings list and a SHIP / FIX FIRST verdict, written to .audit-reports/ with one ledger line per run. Read-only. Use for "end of day review", "review today's changes", "verify everything", or as the final step of the maintenance loop.
---

# End-of-day review — verify, don't trust

**First:** read the *Ground rules* in [../README.md](../README.md) — they bind this run, including
rule 2 (analysis only), rule 11 (CONFIRMED / PLAUSIBLE) and rule 12 (state your cap). This skill
adds nothing to them; its only output is its report at
`.audit-reports/eod-review/<date>-<scope>.md`. The diary-entry-shaped paragraph in §7 is text
*inside* that report, never an edit to `docs/status/agent-context.md`.

**No cap** (rule 12): this step gates the whole day, so it reads everything in scope. Past ~3,000
changed lines it splits into passes (§0) rather than stopping early.

## 0. Scope

```bash
BASE=$(git rev-list -1 --before=midnight HEAD)   # or the ref given as since:<ref>
git branch --show-current                        # must be main (N18)
git status --short
git log --oneline $BASE..HEAD
git diff --stat $BASE                            # today's commits + uncommitted work; this repo often works uncommitted
git ls-files --others --exclude-standard         # new untracked files count too
```

Sort the files into four groups: code, tests, docs, and generated/config. Past ~3,000 changed lines,
review one group per pass and write findings as you go. Never skim.

## 1. External signals — run all, paste the real tails

| Check | Command | Pass when |
|---|---|---|
| tests | `uv sync --extra dev --extra monitoring && uv run pytest -q 2>&1 \| tail -5` | passed ≥ the latest baseline in the implementation logs, and no new failure (name each failing test) |
| frontend, if `agent_monitoring/frontend/` changed | `cd agent_monitoring/frontend && npm run build && npm test` | exit 0 |
| generated views | `python3 scripts/spec_status_rollup.py --check` | exit 0 |
| rendered agent rules | `python3 scripts/render_agent_rules.py --check` | exit 0 |
| docs + surface + parity | `python3 .claude/skills/_shared/repo_audit.py all` | no new findings in the changed files. Report the counts. |
| plugin, if `claude_plugin/` changed | `claude plugin validate --strict claude_plugin` | pass. If there is no `claude` CLI, mark it unverified. |
| secrets and local data (N16) | `git diff $BASE --name-only \| grep -E 'config/local.json\|\.env\|data/.*\.db'` and `git diff $BASE \| grep -nEi '^\+.*(api[_-]?key\|secret\|token\|password)\s*[:=]\s*["'"'"'][^"'"'"']{12,}'` | nothing committed. Uncommitted local `data/*.db` churn is normal; flag it only if committed. |

## 2. Guardrail pass — greps over added and removed lines

`D="git diff $BASE -U0"`. Then check each rule:

| Rule | Look for |
|---|---|
| N1 | `$D -- agent_core \| grep '^+' \| grep -nE 'which\("claude"\)\|\["claude"'`: agent logic that assumes the `claude` CLI |
| N3 | added hard-coded model ids (`claude-`, `gpt-`, `deepseek`), keys or endpoint URLs outside `config/` |
| N4 | a concrete LLM client constructed inside `agent_core/agents/` |
| N5 | `db_sqlite` or `db_postgres` imported anywhere except `agent_monitoring/db.py` |
| N6 | `agent_monitoring/history.py`: a DB write that can run before, or instead of, the JSONL write |
| N7 | target-repo commands run via `subprocess` outside `agent_core/sandbox.py` |
| N8 | an auto-merge, auto-push or self-approve path; an approval the agent resolves itself |
| N9 / N10 / K2 | new lines in `pyproject.toml` or `package.json`; a new service, queue or cache; a second client, engine or log |
| N11 | a new base class, Protocol or factory with a single implementation |
| N12 | deletions in `docs/status/`. One home for the check: [../docs-truth-check/SKILL.md](../docs-truth-check/SKILL.md) §3h, row *Ledger discipline*. Run it from there; report the finding here. |
| N13 | a changed `## Decision` in an ADR that already existed at `$BASE` |
| N14 | any diff in `docs/constitution/0*.md`, `90-*`, `99-*` or `coding-tool-prompt.md` |
| K1 | a seam file changed (the tech-change table) with no ADR written or linked today |
| K3 / K4 / K5 / K6 / K9 / K10 | a new CLI subcommand or route family, a `plugin.json` version bump, an edited SKILL `description`, changed model defaults in `config/config.example.json`, edits under `agent_core/prompts/`, or loosened sandbox limits. Each needs an ask on record in today's diary entries; flag *"Ask First, no recorded ask"* if there is none. |
| K7 | new tests nobody asked for |

## 3. Correctness pass — read every changed function

**Tools:** with the graph, `get_code_snippet` plus `trace_path(name, mode=calls)`. Without it,
`git diff $BASE -- <file>` plus `grep -rn '<name>('`.

For each changed function:

1. **Callers** still match the new signature and return shape. That includes CLI `cmd_*`, route
   handlers, job handlers, tests, and `frontend/src/api.ts` plus `types.ts`.
2. **Tenancy.** Every new or changed query and route is scoped by `org_id`. Reading another org's row
   is critical.
3. **Auth.** A new `/api/*` mutation carries the auth dependency, and the admin gate when it mutates
   config (ADR 0045).
4. **Fail closed.** Guards raise or return on the unhappy path. No `except Exception: pass` around a
   decision, and errors surface.
5. **Both backends.** A store change is applied identically in `db_sqlite.py` and `db_postgres.py`
   (`?` vs `%s` placeholders, JSON, booleans, timestamps) and re-exported by `db.py` (S5).
6. **Migrations.** A new file numbered previous+1 that matches the store code. An existing migration
   is never edited.
7. **Thin handlers** (S6). No LLM call, git operation or long work inside a request.
8. **Deterministic scores** (ADR 0006). No LLM output feeds a number.
9. **Edge cases.** Empty input, `None`, missing config, the first run with no rows, concurrent jobs
   (`RepoLock`), retried webhooks and jobs (idempotency).
10. **Frontend.** Types match the route's JSON, loading and error states are handled, and no org or
    user id is hard-coded.

**No failure scenario (inputs → wrong outcome), no finding.**

## 4. Simplicity pass — read step 1's report, don't re-derive it

`code-simplify` already ran this analysis at step 1 of the loop. Read its report for **this same
`BASE`** — `ls .audit-reports/code-simplify/` and pick the run whose ledger line carries the chain's
`BASE` commit — and record its findings here as low-severity lines, by their ids, without
re-deriving them.

**When there is no report for this `BASE`** — the loop was not run, or step 1 ran against a
different commit: fall back to [../code-simplify/SKILL.md](../code-simplify/SKILL.md) §1's ladder as
a **mechanical** pass over today's diff only — dead code, a duplicated helper, a stdlib
re-implementation you can see in the diff itself. Never run its full judgment pass (§3 dead-code
proof, §4 folder structure) from here; that is a whole skill's worth of work and this step is a
gate, not a rerun. Mark every finding you produce this way **PLAUSIBLE** (rule 11), and say in the
report which `BASE` the missing report would have needed.

## 5. Docs pass — read step 3's report, don't re-derive it

Same rule for `code-docs-align`: read its report for this same `BASE` from
`.audit-reports/code-docs-align/` and carry its findings in as medium-severity lines by id. Absent a
report for this `BASE`, run only [../code-docs-align/SKILL.md](../code-docs-align/SKILL.md) §1's
mechanical signals (`repo_audit.py surface refs mirror`, `bridge` on today's source files) — never
its §2 judgment pass — and mark what you find **PLAUSIBLE**.

Either way, then confirm A3 yourself: each session today wrote exactly one diary entry, in an
implementation log or a stream ledger but not both. And `map/` changed wherever a surface, contract
or module edge did.

## 6. Critic pass — before reporting

Ground rule 11 in [../README.md](../README.md). It used to live here; it is now shared, because
every maintenance skill needs the same bar. Mark each finding CONFIRMED or PLAUSIBLE, drop the rest.

## Ledger

Before picking scope, `tail -20 .audit-reports/eod-review/ledger.md`. After writing the report, append
one line per area reviewed. The seven columns, the append-only rule and the `ok` / `watch` / `act`
verdicts are specified once in [../README.md](../README.md) *The ledger* — here an **area** is
**the run's scope itself** (`today`, `since:<ref>`) — one line per run, not one per file, and `act` means the verdict was FIX FIRST.

The ledger is history, not a to-do list: reading back a month of lines shows whether FIX FIRST days are clustering, and the `findings`
column shows which earlier runs' findings are still being carried. Name any finding id that appears
in three or more consecutive lines — it is not being fixed.

## 7. Report and verdict

**Severity scale:**
- **critical:** data loss, a cross-tenant read or write, an auth bypass, a committed secret, a broken
  Never Do.
- **high:** wrong behaviour on a real path, or a test regression.
- **medium:** backend parity, map or docs drift, an Ask First with no record.
- **low:** simplification.

Write this to `.audit-reports/eod-review/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if needed) and
print it to chat:

```
## EOD review — YYYY-MM-DD — <BASE short>..working tree · <N> files · +<a>/-<d>
Signals: pytest <passed/failed> (baseline <B>) · rollup <exit> · render <exit> · audit <counts> · frontend <exit|n/a>
| # | Sev | File:line | Finding | Failure scenario | CONFIRMED/PLAUSIBLE |
Carried in from earlier steps: code-simplify <ids, report stem | re-derived mechanically | absent> · code-docs-align <same>
Left unexamined: <what was in scope and not looked at — why> (rule 12)
Not verified: <check — why>
Verdict: SHIP | FIX FIRST (#…)
### Ledger line appended
<the one line written to .audit-reports/eod-review/ledger.md for this run>
### Diary entry (for a human or a later session to actually append)
### Maintenance: eod-review (YYYY-MM-DD)
<≤12 lines: the verdict, the signal counts, open findings by number and severity, files the loop's
earlier steps' reports proposed changing>
```

Only include the diary-entry block if the day's loop found something to change, or a high/critical
finding is open — ground rule 10's "no repo file is ever written" means the diary block is just
text in the report, and a clean run carries none, since this skill was never going to write it to `agent-context.md` directly either way.
