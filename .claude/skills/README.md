# Project skills

Two kinds of skill live here:

| Skill | Kind | Changes | Writes code or docs? |
|---|---|---|---|
| [tech-change](tech-change/SKILL.md) | work lane | code + its docs | yes |
| [product-change](product-change/SKILL.md) | work lane | intent in docs | yes (docs) |
| [architecture-review](architecture-review/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [code-simplify](code-simplify/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [code-docs-align](code-docs-align/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [docs-truth-check](docs-truth-check/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [docs-simplify](docs-simplify/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [eod-review](eod-review/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [test-review](test-review/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [prompt-budget-review](prompt-budget-review/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |
| [spec-readiness](spec-readiness/SKILL.md) | maintenance | nothing — chat + optional report, no ledger | **no** |
| [ui-ux-review](ui-ux-review/SKILL.md) | maintenance | nothing — report + ledger to `.audit-reports/` | **no** |

The **maintenance** skills are written for running on cheaper models and non-Claude harnesses
(DeepSeek and similar) for analysis only. **None of them ever edits a file in the repo, code or
docs, in any mode.** Each run's only output is one report file under [`.audit-reports/`](#the-audit-reports-folder).
A human reads that report and decides what to act on, then runs `/tech-change` or `/product-change`
(or edits by hand) in a separate session to actually apply it. This is deliberate, after an earlier
version of these skills edited files directly: analysis and execution are now always two different
sessions, so a bad finding never becomes a bad edit unsupervised.

---

## Ground rules — every maintenance skill, every run

Each skill tells you to read this section first. It is the one copy; the skills do not restate it.

1. **Load the boundaries.** Read [CLAUDE.md](../../CLAUDE.md) §1 and §3 and the *Never Do* table in
   [guardrails.md](../../docs/constitution/product/guardrails.md). Cite rules by ID (N12, K7).
2. **Analysis only, always. No exceptions, no modes.** A maintenance skill never edits, creates,
   deletes, moves or renames any file tracked by the repo — not code, not docs, not a generated
   block, not a config file, not a test. It never runs `--write`, `git checkout -- <file>`, or any
   command that changes a tracked file. The **only** files any maintenance skill may create or
   append to are its own report under `.audit-reports/` and its own append-only
   `.audit-reports/<skill>/ledger.md` (both below). If a finding would need a fix, describe the
   fix precisely enough (file:line, current text/code, proposed text/code) that a later session can
   apply it — do not apply it yourself.
3. **No behaviour change, no feature work is even proposed as a quick fix.** Anything that needs
   one: report it, name the lane (`/tech-change` or `/product-change`), stop.
4. **Never:** commit, push or branch (K8, N18) · run the codebase-memory CLI indexer (N2) · anything
   in rule 2.
5. **Nothing here is pre-authorized.** Reading `git status --short` at the start is still useful
   context for the report (e.g. "this file is already dirty, so treat the diff below as informal"),
   but it is no longer a permission check — this skill isn't editing anything regardless of what it
   finds.
6. **Graph if present, grep if not.** With `codebase-memory-mcp`: `search_graph(..., limit=15)`,
   `get_code_snippet`, `trace_path`. Without it: `grep -rn`, `sed -n '<a>,<b>p'`. Read slabs, not
   whole files. Status ledgers open with an entry index — read that, then `sed` one entry.
7. **Signals are read-only checks, run in `--check` mode only.** Never pass `--write` to
   `spec_status_rollup.py` from a maintenance skill — that edits a tracked file. Run:
   ```bash
   python3 scripts/spec_status_rollup.py --check
   python3 scripts/render_agent_rules.py --check
   ```
   A nonzero exit is a finding to report, not something to fix in this run.
8. **Verify with commands, not belief.** Paste the real tail of each command. State plainly what
   you could not verify and why.
9. **Write like the repo.** English, the existing voice, absolute dates (`YYYY-MM-DD`), links
   relative to the repo root.
10. **One report file per run.** See *The `.audit-reports/` folder* below for where it goes and what it must
    contain. Nothing is ever written to `docs/status/agent-context.md` or any other repo file by a
    maintenance skill — a diary-shaped entry, if the report calls for one, is text *inside* the
    report file, left for a human or a `/tech-change`/`/product-change` session to actually append.
11. **Critic pass before you report — every finding is CONFIRMED or PLAUSIBLE, and nothing else
    ships.** For each finding, reopen the code or doc and try to disprove it. Is there a guard
    upstream? Does an ADR intend this? Then mark it:
    - **CONFIRMED** — you traced it end to end.
    - **PLAUSIBLE** — you could not fully trace it. Say what is missing.

    Drop everything that is neither. A short true list beats a long padded one, and every findings
    table in every skill carries the mark. **This is a shared rule, not `eod-review`'s**, because the
    most destructive output any of these skills produces is a delete proposal from `code-simplify` —
    a wrong one costs working code — and it was the one with the weakest verification while each
    skill was left to invent its own bar.
12. **Stop at a stated cap, and say what you left.** A run that quietly examines the first few files
    and writes a report that looks complete is worse than one that names its own edge. Defaults, per
    run:

    | Skill | Default cap |
    |---|---|
    | `architecture-review` | 8 areas (its §2) |
    | `code-simplify` | ~12 source files, or one package |
    | `code-docs-align` | ~12 source files, or one package |
    | `docs-truth-check` | ~10 docs |
    | `docs-simplify` | 3 files, or one tier-1 file (its §1) |
    | `eod-review` | no cap — it is the gate over the day; its §0 splits a >3,000-line diff into passes instead |
    | `ui-ux-review` | 1 screen per run — its page file plus the components/helpers/copy it alone uses (its §0) |

    `test-review` and `prompt-budget-review` state their own caps in their own files. Any skill may
    override its default the same way. **The number is not the rule** — the rule is that the report
    carries a *Left unexamined* line naming what was in scope but not looked at, and why, so the next
    run starts there instead of re-deriving the same first twelve files.

### Scope argument

Every maintenance skill takes one scope. The default is `today`:

| Scope | Files considered |
|---|---|
| `today` (default) | `BASE=$(git rev-list -1 --before=midnight HEAD); git diff --name-only $BASE` (today's commits plus uncommitted work) and `git ls-files --others --exclude-standard` |
| `since:<ref-or-date>` | same, with `BASE` = that ref, or `git rev-list -1 --before=<date> HEAD` |
| `path:<dir-or-file>` | that subtree only |
| `since-last-review` | same, with `BASE` = the commit on the newest line of that skill's own ledger (below); falls back to `today` when the ledger is absent or empty |
| `full` | whole repo. Run it one package or doc folder at a time, never all in one context. |

`architecture-review` defaults to `since-last-review` when run standalone (in a chain it pins the
`BASE` instead — *Loop order*); every other skill still defaults to `today` and accepts
`since-last-review` when you want a periodic run rather than a daily one.

### The `.audit-reports/` folder

Every maintenance skill writes exactly two things, and nothing else, ever: **one report file per
run**, and **one appended line per area reviewed** in its own ledger (*The ledger*, below).

- **Path:** `.audit-reports/<skill>/<YYYY-MM-DD>-<scope-slug>.md` (e.g.
  `.audit-reports/docs-truth-check/2026-09-12-today.md`). `mkdir -p` the folder if it doesn't exist yet —
  creating `.audit-reports/` itself is not covered by rule 2 above, since nothing in it is a repo doc or
  code file the checks above reason about.
- **Also print the report to chat.** The file is for the next session (or a headless loop) to pick
  up; the chat output is for the human running this one.
- **Never overwrite a prior report.** Each run gets its own dated, scope-suffixed filename. If one
  already exists for today and the same scope, suffix `-2`, `-3`, etc.
- **Format:** each skill's own `## N. Report` section below gives its report's shape. Every report
  ends with the same `### Hand-off` block (files it *would* change and why, findings left open) so
  the next step in a loop, or a later `/tech-change`/`/product-change` session, has what it needs
  without re-deriving it.
- **Whether `.audit-reports/` is committed is the user's call**, not this skill's — don't add it to
  `.gitignore` and don't `git add` it yourself either way.

### The ledger — what has already been looked at, and when

Every maintenance skill keeps one at `.audit-reports/<skill>/ledger.md`. It is the memory a periodic
run needs: without it, run N+1 re-reads whatever changed yesterday and never revisits the areas
nobody has touched in months — which is exactly where the expensive problems sit.

**Format — the same seven columns in every skill.** Create the file with this header if absent:

```
| date | commit | area | reason | verdict | findings | report |
|---|---|---|---|---|---|---|
| 2026-09-16 | 4c83154 | R1 | changed | ok | — | 2026-09-16-today |
| 2026-09-16 | 4c83154 | agent_core/context/ | upstream of R1, never reviewed | act | A2,A3 | 2026-09-16-today |
```

| Column | What goes in it |
|---|---|
| `date` | `YYYY-MM-DD` of the run |
| `commit` | short sha of the `BASE` the run used — this is what `since-last-review` reads |
| `area` | a **stable name**, never a line number and never a transient path. What counts as an area is per skill (table below) |
| `reason` | why this area was in the run: `changed`, `never reviewed`, `scheduled`, or `upstream of <area>` / `downstream of <area>` |
| `verdict` | `ok` (sound, nothing to do) · `watch` (a smell, no finding written) · `act` (at least one finding) |
| `findings` | the finding ids from that run's report, comma-separated, or `—`. For a run that ran `repo_audit.py`, also carry the check counts that run saw (`links:33 dupes:4`), so the next run can subtract this line's counts and report the **new** findings instead of the standing debt |
| `report` | the report file's `<date>-<scope-slug>` stem; the folder is implied |

**What an area is, per skill:**

| Skill | An area is |
|---|---|
| `architecture-review` | a `map/03` runtime-flow label, a module or package path, a route or CLI command, or a unit/spec id |
| `code-simplify` | a source file or package path |
| `code-docs-align` | a source file, keyed by its path — its doc home goes in the report, not the ledger |
| `docs-truth-check` | a doc file path, or the name of a generated block |
| `docs-simplify` | a doc file path |
| `eod-review` | the run's scope itself (`today`, `since:<ref>`) — one line per run, not per file |
| `test-review` | a source file or package path — the same keying as `code-simplify`, so the two ledgers line up. A test file is keyed by the source file it covers, not by its own path |
| `prompt-budget-review` | a prompt surface: an agent, a prompt template, or a config key that sets a budget |
| `ui-ux-review` | a screen: one file under `agent_monitoring/frontend/src/pages/` (or a routed top-level component), keyed by its path; shared components get their own line when they are the subject of a finding |

**Rules, the same for every maintenance skill:**

- **Append-only.** Never rewrite or delete an earlier line, even a wrong one — append a corrected
  line instead. The newest line for an area wins.
- **One line per area per run.** A run that reviewed nothing still appends nothing; say so in the
  report.
- **Skip what this same `BASE` already covered.** If an area's newest line carries the current
  `BASE` commit, it was reviewed in this same state — don't re-review it.
- **Read it before you pick scope**, not after: `tail -20 .audit-reports/<skill>/ledger.md`.
- **It is not a report.** Nothing narrative goes in it; the reasoning lives in the report the
  `report` column names.

Skills that walk outward from what changed (`architecture-review` today) use the ledger to rank
which un-reviewed neighbours to pull in, and cap how many. Skills that only look at what changed use
it as a history: the same file coming back `act` four runs running is itself a finding.

### Shared checker

[`_shared/repo_audit.py`](_shared/repo_audit.py) is read-only and deterministic. It exits 1 when a
check finds something.

```bash
python3 .claude/skills/_shared/repo_audit.py links     # broken relative links in live docs
python3 .claude/skills/_shared/repo_audit.py refs      # `path` / `path::symbol` in current-truth docs that don't resolve
python3 .claude/skills/_shared/repo_audit.py dupes     # paragraphs duplicated verbatim across docs
python3 .claude/skills/_shared/repo_audit.py surface   # CLI subcommands and API routes missing from map/05
python3 .claude/skills/_shared/repo_audit.py mirror    # store functions not mirrored across db_sqlite / db_postgres / db.py
python3 .claude/skills/_shared/repo_audit.py size      # largest live docs, ≈tokens
python3 .claude/skills/_shared/repo_audit.py bridge <src-file>...   # doc sections bound to a source file
python3 .claude/skills/_shared/repo_audit.py all       # links refs dupes surface mirror
```

The repo already carries debt against these checks, so the absolute count is not the signal — the
delta is. The prior count lives in the ledger's `findings` column (*The ledger*, above): read the
newest line, subtract, and report what is new. Record this run's counts on the line you append.
Judge a run by **no new findings in scope**, not by zero.

---

## Loop order

When a loop agent runs the maintenance skills in sequence, use this order:

```
0 architecture-review ──► 1 code-simplify ──► 2 test-review ──► 3 code-docs-align ──► 4 docs-truth-check ──► 5 docs-simplify ──► 6 eod-review
  (is the shape right,     (code settles)     (what is         (docs follow code)    (docs say it once,      (compress what is    (read-only gate
   in code and in how                          untested, and                         and it's true)           now correct)          over all of it)
   the work was split)                         which tests
                                               earn their keep)
```

`prompt-budget-review` is **outside** this loop. It is periodic, not diff-driven: run it weekly, or
after any change under `agent_core/agents/`, `agent_core/prompts/`, `agent_core/models/` or
`config/`. A day's diff is the wrong trigger for it — a prompt budget goes wrong by accumulation,
not by the edit in front of you. `ui-ux-review` is outside it for the same reason, with the same
cadence logic: run it weekly, after any change under `agent_monitoring/frontend/src/`, or whenever a
user reports a UX gap — that last trigger is the one that has produced every real UI/UX review in
this repo so far.

Why this order — even though **no step edits anything**, each step's analysis assumes the state the
earlier steps would have produced, so read them as if applied in this order before writing findings
that build on one another:

- **Shape before size.** `architecture-review` runs first because it can conclude that a piece of
  code should not exist in that place at all — there is no point proposing a tighter form (step 1)
  or a doc row (step 3) for a flow that is about to move. It is also the only step that reviews how
  the *work* was split, which is a `/product-change` finding, not a code one.
- **Code next.** Docs alignment should be judged against what the code *would* look like once
  code-simplify's findings are applied — read its report before writing code-docs-align's, so you
  aren't proposing a doc fix for a wiring detail code-simplify already flagged for removal.
- **Tests after the code settles, before the docs.** `test-review` runs at step 2 because a gap
  reported against code that step 1 has just proposed deleting is a gap nobody should fill — read
  code-simplify's report first and skip anything it marked `delete`. It runs *before* code-docs-align
  because its findings are about code, not docs, and because a missing test is often the reason a doc
  row and the code drifted apart in the first place. It is `code-simplify`'s counterpart over
  `tests/`: the same two questions, *what is missing* and *what does not earn its keep*, asked of the
  suite rather than the source.
- **Align before truth-check.** Alignment findings describe what the docs would say about wiring;
  truth-check then reasons about duplicate copies and stale status on top of that.
- **Simplify docs last among the doc steps.** No point proposing token cuts to text that truth-check
  just flagged as wrong — read its report first.
- **Review last.** It reads every earlier step's `.audit-reports/` report plus the actual (unchanged) repo,
  and writes the run's one combined verdict.

**One `BASE` for the whole chain.** The chain's first step resolves `BASE` once — step 0 in a full
loop, step 1 in a daily one — and every later step uses that same commit verbatim, passed down in
the hand-off block next to the report path. Otherwise step 6 gates a different diff from the one
step 1 reported on and the hand-offs stop lining up. `architecture-review`'s `since-last-review`
default (its §0) is the default for a **standalone** run of that skill; in a chained run it only
decides the chain's starting commit, and no later step re-resolves its own.

**Gates between steps:** since nothing is edited, there is no revert-and-continue gate anymore. A
step only stops the loop if its own signals (pytest, `--check`, `repo_audit.py`) fail outright —
report that, and let the human decide whether the remaining steps still make sense to run against
possibly-broken signals.

Each step ends its report with a `### Hand-off` block naming the files it *would* change and the
findings it left open. Pass that block, plus the report file's path under `.audit-reports/`, to the next
step. Where your harness allows, run **each step in a fresh context**: the hand-off plus the report
file carry everything the next step needs.

### Cadence

| When | Steps |
|---|---|
| **Daily, end of day** | 1 (scope `today`) → 2 → 3 → 4 → 6. **No step 0, deliberately:** the architecture walk's backward half re-reads the same neighbouring areas at a one-day interval and only pays for itself over a longer one. Step 5 (`docs-simplify`) is weekly for the same reason — a day's prose does not grow enough to be worth trimming. |
| **Weekly** | **0** (scope `since-last-review`) → 1 (scope `path:<one package>`) → 2 → 3 → 4 → 5 (tier 1 + two big docs) → 6 |
| **After a big merge or refactor** | **0** (`since:<ref>`) → 3 (`since:<ref>`) → 4 → 6 |
| **Periodic, off the loop** | `prompt-budget-review` — weekly, or after any change under `agent_core/agents/`, `agent_core/prompts/`, `agent_core/models/` or `config/` |
| **Periodic, off the loop** | `ui-ux-review` — weekly, after any change under `agent_monitoring/frontend/src/`, or when a user reports a UX gap (its §0 defaults to `since-last-review`) |

`architecture-review` is the periodic one: its default `since-last-review` scope reads its own
ledger, so running it weekly picks up everything changed since the last run *plus* a bounded set of
neighbouring areas that have gone longest without a look. Running it daily is fine but mostly
re-reads the same areas; running it only after a refactor loses the backward half's value.

Every run in every cadence is analysis-only. Applying any of it — editing code, editing docs,
appending a diary entry — is a separate, later `/tech-change` or `/product-change` session that
starts from the `.audit-reports/` reports.

### Running it

These are plain markdown. Any harness that can read a file and run shell commands can follow them.

- **Claude Code, including one pointed at an Anthropic-compatible model endpoint:** skills here load
  automatically. Invoke with `/code-docs-align today`, or run headless:
  ```bash
  # step 0 resolves BASE for the whole chain; every later step is given that same commit
  BASE=$(tail -1 .audit-reports/architecture-review/ledger.md | awk -F'|' '{gsub(/ /,"",$3); print $3}')
  BASE=${BASE:-$(git rev-list -1 --before=midnight HEAD)}
  claude -p "/architecture-review since:$BASE" || exit 1
  for s in code-simplify test-review code-docs-align docs-truth-check docs-simplify eod-review; do
    claude -p "/$s since:$BASE" || break
  done
  ```
- **Any other agent harness:** give it the prompt
  `Follow .claude/skills/<skill>/SKILL.md exactly. Scope: today. Read .claude/skills/README.md "Ground rules" first.`
  Loop over the maintenance skill names in the order above, stopping when a gate fails, and give
  every step the same `BASE`.
