# Project skills

Two kinds of skill live here:

| Skill | Kind | Changes | Writes code? |
|---|---|---|---|
| [tech-change](tech-change/SKILL.md) | work lane | code + its docs | yes |
| [product-change](product-change/SKILL.md) | work lane | intent in docs | no |
| [code-simplify](code-simplify/SKILL.md) | maintenance | code, behaviour-preserving only; folder moves are proposals | only in `apply` mode |
| [code-docs-align](code-docs-align/SKILL.md) | maintenance | docs, to match the code | no |
| [docs-truth-check](docs-truth-check/SKILL.md) | maintenance | docs, to state today's truth once | no |
| [docs-simplify](docs-simplify/SKILL.md) | maintenance | docs, fewer tokens, same information | no |
| [eod-review](eod-review/SKILL.md) | maintenance | nothing (report + one diary entry) | no |

The five **maintenance** skills are written for running on cheaper models and non-Claude harnesses
(DeepSeek and similar) for docs upkeep and simplification. **They never build features.** A finding
that needs new behaviour is reported as a `/tech-change` item and left for a feature session.

---

## Ground rules — every maintenance skill, every run

Each skill tells you to read this section first. It is the one copy; the skills do not restate it.

1. **Load the boundaries.** Read [CLAUDE.md](../../CLAUDE.md) §1 and §3 and the *Never Do* table in
   [guardrails.md](../../docs/constitution/product/guardrails.md). Cite rules by ID (N12, K7).
2. **No behaviour change, no feature work.** Anything that needs one: report it, name the lane, stop.
3. **Never:** commit, push or branch (K8, N18) · rewrite or reorder a dated entry in `docs/status/`
   (N12) · edit an ADR's decision (N13) · edit the core constitution `docs/constitution/00`–`99` or
   `coding-tool-prompt.md` (N14) · touch `docs/archive/` · hand-edit a
   `<!-- BEGIN/END GENERATED -->` block (edit its source, regenerate) · touch a seam (K1) · add tests
   (K7) or dependencies (K2) · run the codebase-memory CLI indexer (N2).
4. **Pre-existing work is not yours.** At the start of a run, save `git status --short`. Do not edit a
   file that was already modified then — report instead. This is what makes reverting your own edit
   safe.
5. **Graph if present, grep if not.** With `codebase-memory-mcp`: `search_graph(..., limit=15)`,
   `get_code_snippet`, `trace_path`. Without it: `grep -rn`, `sed -n '<a>,<b>p'`. Read slabs, not
   whole files. Status ledgers open with an entry index — read that, then `sed` one entry.
6. **Hooks may not run in your harness.** Before finishing any run that edited files, run what the
   Stop hook would:
   ```bash
   python3 scripts/hooks/docs_bridge_refresh.py
   python3 scripts/spec_status_rollup.py --write && python3 scripts/spec_status_rollup.py --check
   python3 scripts/render_agent_rules.py --check
   ```
7. **Verify with commands, not belief.** Paste the real tail of each command. State plainly what
   you could not verify and why.
8. **Write like the repo.** English, the existing voice, absolute dates (`YYYY-MM-DD`), links
   relative to the file you are editing.
9. **One diary entry per run, at most.** In a loop, only `eod-review` writes it. A skill run on its own
   writes its own. Either way: append ≤12 lines to
   [docs/status/agent-context.md](../../docs/status/agent-context.md) as
   `### Maintenance: <skill or loop> (YYYY-MM-DD)`, and only if files changed or a high/critical
   finding is open. A clean run with no edits leaves no entry.

### Scope argument

Every maintenance skill takes one scope. The default is `today`:

| Scope | Files considered |
|---|---|
| `today` (default) | `BASE=$(git rev-list -1 --before=midnight HEAD); git diff --name-only $BASE` (today's commits plus uncommitted work) and `git ls-files --others --exclude-standard` |
| `since:<ref-or-date>` | same, with `BASE` = that ref, or `git rev-list -1 --before=<date> HEAD` |
| `path:<dir-or-file>` | that subtree only |
| `full` | whole repo. Run it one package or doc folder at a time, never all in one context. |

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

Why this order:

- **Code first.** It is the only step that edits code. Every step after it must see the final code.
  Otherwise the docs get aligned to code that then changes.
- **Align before truth-check.** Alignment fixes what the docs say about wiring. Truth-check then
  removes the duplicate copies and stale status that alignment may have exposed.
- **Simplify docs last among the doc steps.** Compressing text that is still wrong only hides it.
  And a restated copy that truth-check already replaced with a link no longer needs trimming.
- **Review last, and read-only.** It verifies the day's work and every earlier step's edits, and
  writes the run's single diary entry.

**Gates between steps:**

| After step | Continue only if | Otherwise |
|---|---|---|
| 1 code-simplify | full `uv run pytest` has no new failures vs. its recorded baseline | revert that step's files (they were clean at start, rule 4), report, go on to step 2 |
| 2–4 | `spec_status_rollup.py --check` exits 0 and `git diff --name-only` shows only `.md` files changed by that step | stop the loop and report |
| 5 | — | the verdict is the loop's output |

Each step ends its report with a `### Hand-off` block listing the files it changed and the findings
it left open. Pass that block to the next step. Where your harness allows, run **each step in a fresh
context**: the hand-off plus `git diff` carry everything the next step needs.

### Cadence

| When | Steps | Mode |
|---|---|---|
| **Daily, end of day** | 1 (`review`, scope `today`) → 2 → 3 → 5 | code-simplify only *reports* on today's diff, flagging over-engineering while it is fresh |
| **Weekly** | 1 (`apply`, scope `path:<one package>`) → 2 → 3 → 4 (tier 1 + two big docs) → 5 | the only run that edits code |
| **After a big merge or refactor** | 2 (`since:<ref>`) → 3 → 5 | — |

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
