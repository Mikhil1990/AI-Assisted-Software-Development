# Project skills

Two kinds of skill live here:

| Skill | Kind | Changes | Writes code or docs? |
|---|---|---|---|
| [tech-change](tech-change/SKILL.md) | work lane | code + its docs | yes |
| [product-change](product-change/SKILL.md) | work lane | intent in docs | yes (docs) |
| [code-simplify](code-simplify/SKILL.md) | maintenance | nothing — report to `.audit-reports/` | **no** |
| [code-docs-align](code-docs-align/SKILL.md) | maintenance | nothing — report to `.audit-reports/` | **no** |
| [docs-truth-check](docs-truth-check/SKILL.md) | maintenance | nothing — report to `.audit-reports/` | **no** |
| [docs-simplify](docs-simplify/SKILL.md) | maintenance | nothing — report to `.audit-reports/` | **no** |
| [eod-review](eod-review/SKILL.md) | maintenance | nothing — report to `.audit-reports/` | **no** |

The five **maintenance** skills are written for running on cheaper models and non-Claude harnesses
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
   command that changes a tracked file. The **only** file any maintenance skill may create or
   append to is its own report under `.audit-reports/` (below). If a finding would need a fix, describe the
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

### Scope argument

Every maintenance skill takes one scope. The default is `today`:

| Scope | Files considered |
|---|---|
| `today` (default) | `BASE=$(git rev-list -1 --before=midnight HEAD); git diff --name-only $BASE` (today's commits plus uncommitted work) and `git ls-files --others --exclude-standard` |
| `since:<ref-or-date>` | same, with `BASE` = that ref, or `git rev-list -1 --before=<date> HEAD` |
| `path:<dir-or-file>` | that subtree only |
| `full` | whole repo. Run it one package or doc folder at a time, never all in one context. |

### The `.audit-reports/` folder

Every maintenance skill writes exactly one report file per run, and that report file is the only
thing it ever writes to disk.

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

The repo already carries debt against these checks. Judge a run by **no new findings in scope**, not
by zero.

---

## Loop order

When a loop agent runs the maintenance skills in sequence, use this order:

```
1 code-simplify ──► 2 code-docs-align ──► 3 docs-truth-check ──► 4 docs-simplify ──► 5 eod-review
  (code settles)     (docs follow code)    (docs say it once,     (compress what is    (read-only gate
                                            and it's true)          now correct)          over all of it)
```

Why this order — even though **no step edits anything**, each step's analysis assumes the state the
earlier steps would have produced, so read them as if applied in this order before writing findings
that build on one another:

- **Code first.** Docs alignment should be judged against what the code *would* look like once
  code-simplify's findings are applied — read its report before writing code-docs-align's, so you
  aren't proposing a doc fix for a wiring detail code-simplify already flagged for removal.
- **Align before truth-check.** Alignment findings describe what the docs would say about wiring;
  truth-check then reasons about duplicate copies and stale status on top of that.
- **Simplify docs last among the doc steps.** No point proposing token cuts to text that truth-check
  just flagged as wrong — read its report first.
- **Review last.** It reads every earlier step's `.audit-reports/` report plus the actual (unchanged) repo,
  and writes the run's one combined verdict.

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
| **Daily, end of day** | 1 (scope `today`) → 2 → 3 → 5 |
| **Weekly** | 1 (scope `path:<one package>`) → 2 → 3 → 4 (tier 1 + two big docs) → 5 |
| **After a big merge or refactor** | 2 (`since:<ref>`) → 3 → 5 |

Every run in every cadence is analysis-only. Applying any of it — editing code, editing docs,
appending a diary entry — is a separate, later `/tech-change` or `/product-change` session that
starts from the `.audit-reports/` reports.

### Running it

These are plain markdown. Any harness that can read a file and run shell commands can follow them.

- **Claude Code, including one pointed at an Anthropic-compatible model endpoint:** skills here load
  automatically. Invoke with `/code-docs-align today`, or run headless:
  ```bash
  for s in code-simplify code-docs-align docs-truth-check docs-simplify eod-review; do
    claude -p "/$s today" || break
  done
  ```
- **Any other agent harness:** give it the prompt
  `Follow .claude/skills/<skill>/SKILL.md exactly. Scope: today. Read .claude/skills/README.md "Ground rules" first.`
  Loop over the five names in the order above, stopping when a gate fails.
