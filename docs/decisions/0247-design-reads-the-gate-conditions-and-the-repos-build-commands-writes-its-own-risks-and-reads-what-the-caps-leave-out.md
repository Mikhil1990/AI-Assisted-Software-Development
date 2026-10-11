# 0247. Design reads the gate conditions and the repo's build commands, writes its own risks, and reads what the caps leave out

**Status:** Accepted — code built 2026-10-02, owner demo pending; §4 narrowed by [ADR 0261](0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md) (2026-10-11: repo-docs pages are chosen from a table of contents and read whole, not all read in parts)
**Date:** 2026-10-02
**Stream:** `agent-context`
**Builds on:** [ADR 0238](0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) (the run's bundle and caps), [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (not cost-cut), [ADR 0246](0246-the-design-run-waits-for-its-questions-a-decision-is-asked-once-and-ai-can-decide-is-a-recorded-delegation.md).
**Supersedes in part:** [ADR 0217](0217-the-stage-path-is-suggested-by-ai-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §3's rule that the Design run adds no structured fields of its own — for **risks only**; [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-that-is-ready-for-it.md) §1's "the bundle never returns the docs mirror" — for the **named build-command pages only**.

## Problem
Request 6467c069 (owner's words, 2026-10-02): the security reviewer's conditions and the UX designer's intent never reached the spec or test plan (no delete, GDPR, minimise or retain wording anywhere); the Design run only copied the Analysis fields; the task file said "run the commands from CLAUDE.md" because the commands were in the mirrored docs the run does not read; and the brief and repo docs were cut at 6,000 / 24,000 characters (8 of 30 repo-docs pages read).

## Decision (owner-closed 2026-10-02)
1. **D5.** The security reviewer's constraints and the UX designer's intent (the request's stored halves, the same source the gates copy) ride the run bundle (`dossier.gate_conditions`) into a prompt section of their own. Design must end its Spec Plan with `### Required checks` stating every line; if the model leaves that heading out, `plan_build._with_required_checks` appends the same lines verbatim. The QE agent's prompt requires a test case for every Required-checks line and a `coverage_notes` entry for any it cannot cover.
2. **P5.** Design writes its own `## Design risks` (a different heading from Analysis's `## Risks`), stored as `feature_spec.payload.design_risks`. The Analysis fields are still carried forward unchanged.
3. **P8.** The bundle gains `build_commands`: the mirrored root `CLAUDE.md` / `AGENTS.md`, plus each mirrored page they name by path that is ≤ 12,000 characters and carries a run command. Verbatim, read-only. The repo profile is **not** refreshed (ADR 0096 §5 stands). Design's task file must give the real commands.
4. **Caps — split, never cut.** The caps stay as the size of the prompt slots. Everything a cap leaves out (the brief's tail, answers, learnings, digests, repo-docs pages, build-command pages) is read whole, in 20,000-character parts, by `FeaturePlanningAgent._read_overflow` — one model call per part, same model, no new model key — and arrives in the prompt as "Notes from a full read". A failed part fails the run (ADR 0238 VD8). The manifest row records the characters read this way (`pass_chars`) and the panel says so.

## Rejected
Raising the caps and warning (still cuts on a bigger repo); refreshing the profile (ADR 0096 §5, one more drafted document that can go stale).

## Consequences
No migration. Every planning run (Analysis, Design, level-2) now makes one extra call per 20,000 characters over its caps — about 7 on the SMS repo. Claude Code's `plan-context` is unchanged (it reads through its own session). Notes are model output: a real model's quality is not checked here.
