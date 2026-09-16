---
name: spec-readiness
description: Pre-flight check on one spec's one task file before a Mode B implementation session spends tokens on it — duplicate reading lists across sibling tasks, more than one migration in a session, an Evaluation Criterion no command or observation can settle, or a step that re-opens a decision an ADR already closed. Analysis only, per-session not periodic — prints findings to chat, no ledger. Use for "is this task ready", "spec readiness check", "pre-flight this task file", or right before starting Mode B on a spec.
---

# Spec readiness — catch a bad work split before the tokens are spent, not after

Run this once, at the very start of a Mode B session (CLAUDE.md §2.3), against the **one spec and
one task file** the session is about to implement — never a whole spec, never the whole catalog.
It exists because `architecture-review` Check C (work-split review) only catches a bad split
*after* a session already spent its tokens on it; this catches the same class of problem before the
first edit.

This is per-session, not periodic: it has no ledger and no scope argument. Run it fresh every time,
on whatever task file is next.

## 1. Inputs

```bash
SPEC=docs/constitution/specs/<phase>/<spec-dir>
TASK=$SPEC/tasks/<NN-slug>.md
sed -n '1,12p' $SPEC/spec-plan.md   # Status line
ls $SPEC/tasks/
```

Read the task file in full, the spec plan's *Start here* and *Decisions Required Before
Implementation* / *Verified Decisions* tables, and every sibling task file's own reading list /
`⚠️ Before you start` block (not their full bodies — just what each one says it reads and does).

## 2. Checks

**Duplicate reading list.** Compare this task file's stated reading list (files it says to read
before starting) against every sibling task file's list. An identical or near-identical list
appearing in two task files is the cost made visible twice — the U3/U4 signal named in this session's
brief. Report the overlap and which files are shared, so a `/product-change` session can decide
whether the two tasks should be one session or the shared reading should move to the spec plan's own
*Start here*.

**More than one migration.** `grep -c "alembic\|migration" $TASK` plus a read for any step that adds
or edits a file under a migrations directory. CLAUDE.md §2 (the two conditions binding a grouped
session) caps this at one migration per session at most — a task file that plans two is a finding,
not a style note, because the second migration is the one that ships unverified.

**Every Evaluation Criterion is settleable.** Read the task file's Evaluation Criteria list line by
line. Each one must name a command, an exact count, or a structural property an external signal can
confirm (`uv run pytest`, `git diff --stat`, a named CLI invocation and its expected output) — never
a qualitative judgment ("the code is clean", "works as expected") with nothing to run against it.
Flag any criterion that cannot be settled by a stated command or observation.

**No step forks a closed decision.** Cross-reference each step against the spec plan's *Verified
Decisions* table and any ADR it links. A step phrased as a fork — "either use X, or a one-off
script", "if time permits, do Y instead" — where X or Y was already decided and struck from
*Decisions Required* is the CLAUDE.md §2.2 failure: offering the cheap branch of a closed decision
guarantees the cheap branch. Quote the forking language and the ADR/row that already closed it.

## 3. What this never does

Analysis only, same as every maintenance skill (`../README.md` rule 2) — it never edits the task
file, the spec plan, or any ADR, even to fix a duplicate reading list or reword a forked step. It
names the problem; fixing the task file is that same Mode B session's own judgment call, or a
`/product-change` session if the fix is to the spec's shape rather than its wording.

No ledger, no `.audit-reports/` file — print findings to chat only. If chat output alone would be
lost (a headless/async session with no human reading chat live), also write one report to
`.audit-reports/spec-readiness/<YYYY-MM-DD>-<spec>-<task>.md` so the finding isn't silently dropped;
an interactive session with a human present does not need the file.

## 4. Report

```
## spec-readiness — <spec>/<task-file>
Duplicate reading list: <sibling task + shared files, or "none found">
Migrations in this task: <count> <flag if >1>
Evaluation Criteria not settleable by a command/observation: <list, or "none">
Steps forking a closed decision: <step + ADR/row that already closed it, or "none found">
Verdict: ready / not ready — <one line why>
```

If the verdict is **not ready**, name the smallest fix (split the task, cite the closed decision,
rewrite one criterion) — the session can apply it inline as part of Mode B's own judgment, since this
check is advisory pre-flight, not a separate analysis-only lane the way the periodic skills are.
