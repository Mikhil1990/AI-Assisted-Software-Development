# Task 05 — precedence in the header, the plugin hook, and the rare contradiction nudge

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D9 · **Governing ADR:** [0096](../../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) §7 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0096 §7 and [ADR 0031](../../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
  **in full**, plus the spec's Review Notes 10 and 11.
- **The two constraints that decide this task's shape:**
  1. **Materialization is the base path.** The file is on disk for whichever coding tool the customer
     runs. The plugin hook is an affordance *on top*. **No capability may exist only in that hook** —
     that is ADR 0031, and it is the difference between a supported design and a Claude-Code-only one.
  2. **Their file is authoritative-adjacent, not suppressed.** Auto-loading a repo's own `AGENTS.md` /
     `CLAUDE.md` is baked into the coding tools and cannot be turned off from our side. We do not try.
- `claude_plugin/` carries only `skills/` today and **no hooks directory**. This task adds its first
  one. That is a plugin-surface change — the `map/` row and `docs/status/plugin-packaging.md` are part
  of the work, not an afterthought.
- Record `uv run pytest` before your first edit. `tasks/03` (the header placeholder) must be done.

## Steps

1. **The precedence paragraph**, written into the header by the template — this exact substance, in
   the file itself, because that is the only place a coding tool will read it:
   > This file is the authoritative execution contract for this repository, maintained in <product>
   > and refreshed on every run. Other `AGENTS.md` / `CLAUDE.md` files in this tree are still valid
   > local knowledge and should be read; where one contradicts this file, **this file wins**, and the
   > contradiction should be reported so the repository's own file can be corrected.
   Note what it does **not** say: it never tells a session to ignore their file, and it never claims
   to be the only source.
2. **Plugin `SessionStart` hook.** Create `claude_plugin/hooks/` with a hook that locates the resolved
   `.sdlc-agent*/AGENTS.md` in the working tree and points the session at it. It **reads and points —
   it does not fetch, decide or gate.** If the file is absent, it exits silently: a session in a tree
   we have never materialized into must not be interrupted. Bump the plugin version and validate.
3. **One precedence line in each `SKILL.md`** (all nine under `claude_plugin/skills/`), naming the
   materialized path and the precedence rule. This is the tool-neutral half of the affordance: a skill
   works even where the hook does not run.
4. **The contradiction check.** Compare the commands named in *their* mirrored `AGENTS.md`/`CLAUDE.md`
   against the commands in our profile. A contradiction is: **their file names a command for the same
   job that ours knows to be wrong** — ours has a different command for that job, or theirs names one
   that `tasks/06`'s classifier has already seen fail to invoke. Nothing else is a contradiction.
5. **The nudge, and its restraint.** On a contradiction, attach a note to the run naming both commands
   and saying the repository's own file should be updated by whoever owns it. **We never write their
   file.** It fires **once per contradiction per profile version** — de-duplicated on
   `repo_profile_version` from `tasks/04` — and **never** on "ours has more detail", "ours has more
   sections", or a difference in wording. A notice that fires every run becomes wallpaper and takes
   the genuine contradictions with it.
6. Reconcile whatever the `docs_sync` hook names; `map/` rows for the new plugin hook and the skills'
   changed preamble; a line in `docs/status/plugin-packaging.md`.

## Evaluation Criteria

- `claude plugin validate --strict` passes on the bumped plugin. Paste the output.
- In a tree with a materialized profile, the hook resolves the path; in a tree without one, it exits
  `0` and emits nothing. Show both runs.
- Every one of the nine `SKILL.md` files contains the precedence line
  (`grep -c` across `claude_plugin/skills/*/SKILL.md` returns 9).
- Given their `AGENTS.md` saying `make test` and ours saying `uv run pytest -m "not integration"`,
  one note is produced. Given their file saying the **same** command with different wording, or saying
  less than ours, **no note** is produced. Show both cases.
- Re-running with an unchanged `repo_profile_version` produces **no second note**.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Writing to their `AGENTS.md` — never, under any circumstance. Suppressing their file's auto-load.
Rendering a `CLAUDE.md` of our own (VD12). The staleness classifier itself (`tasks/06` — this task
consumes its verdict where available and works without it).

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — as `tasks/01`, plus where `tasks/06`
starts. Stream `agent-context`. No stream-ledger entry, no `direction-wedge.md` line.
