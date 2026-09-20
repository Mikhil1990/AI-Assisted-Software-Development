# tasks/02 — Docs, map and plugin reconcile; close the spec

**Spec:** [phase-b/52](../spec-plan.md) · **Governing ADR:** [0180](../../../../../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md)
· **Depends on:** tasks/01 — its Evaluation Criteria are verified in full before this task starts
(docs reconcile to the code tasks/01 leaves behind).

## ⚠️ Before you start

- Read ADR 0180's Reference-sweep table — rows marked "reconciled by the spec" are this task's
  worklist; rows marked "not reconciled" (migration 0007, `docs/status/*`, `docs/archive/`,
  `docs/decisions/*`, `build/lib/`) must **not** be touched (N12; archive is never a target).
- Every map/ edit below is **mandatory, not advisory**: a surface/agent edge changed in tasks/01,
  and "if a change needed an ask, it needs a map edit" (CLAUDE.md §3.1).
- The SKILL.md edit is body prose only — the frontmatter `description` is the auto-trigger contract
  and is not edited (K5; Review Note 5).
- This task ends the spec: the full-suite pytest run, the Status-line flip, the implementation-log
  entry and the map/ docs are all closed here (§9 close-the-loop).

## Steps

1. **map/ — the implementation graph.**
   - `map/05-surface-map.md`: delete the `correct` row (`:18`).
   - `map/01-feature-map.md`: update the Code Correction feature rows (`:66`, `:73` — "Invoked by"
     loses `agent-cli correct`; the note loses the correct-path ticket plumbing reference), the
     `:157` note, and the Types/Persists rows (`:178`, `:179`) — `code_correction_pr` leaves the
     gate-type lists (name it as retired by ADR 0180, so the history reads true).
   - `map/03-runtime-flows.md`: retire flow R2 (`:38–48`) — mark it retired by ADR 0180 with one
     sentence pointing at the governed path, or fold it into R3's description; update the `:65` and
     `:68` gate rows that name `code_correction_pr`.
   - `map/04-data-contracts.md`: update the two vestigial notes (`:60`, `:172`) — `code_correction_pr`
     no longer populates `GuardrailWriteResult`'s leftover `branch`/`pr_url` shape or the `persona`
     column; name the fields dead, not vestigial-for-a-live-consumer.
2. **architecture/ — how it works.**
   - `05-building-block-view.md` (`:94`, `:133`): `cmd_correct` leaves the CLI verb lists.
   - `06-runtime-view.md` (`:30`, `:43`): the correction runtime view describes only the governed
     path; the `code_correction_pr` gate mention goes.
   - `08-crosscutting-concepts.md` (`:145`): drop the `agent-cli correct` example.
   - `blocks/code-correction.md` (`:14`, `:47`, `:58`): the block describes one entry (the skill)
     and one gate (`code_correction_patch`); the subprocess path and the `code_correction_pr` row
     (`:47`, `:58`) go, marked retired by ADR 0180.
   - `architecture/09`'s ADR index **is not edited** — it renders from ADR 0180's heading and
     Status line; run the rollup in step 5.
3. **product docs — who decides what.**
   - `docs/product/approval-model.md`: the type lists (`:25`), the `persona` column row (`:35`), the
     `:53` escalation mention, the `:86` diagram line, and the `:104` table row.
   - `docs/product/hitl-decision-model.md` (`:29`, `:31`): rows 7 and 9 describe the governed
     `code_correction_patch` gate and the PR merge gate for the skill's PR; no `code_correction_pr`.
   - `docs/product/personas.md` (`:34`, `:71`, `:86`): the tech-lead row and the `developer` note
     reference the retired type as history or drop it — never as a live gate.
4. **plugin prose + workflow row.**
   - `claude_plugin/skills/code-correction/SKILL.md` (`:13`, `:64`, `:97`, `:166–169`): the three
     references to the subprocess twin become the governed statement — the skill is the only path;
     its patch lands via the `code_correction_patch` approval and `fix_ready` (ADR 0180). Body
     prose only (K5). Same for `claude_plugin/README.md` (`:31`, `:39`).
   - `docs/architecture/workflows/02-persona-work-cycle.md` row 11: append the explicit retire note
     — `agent-cli correct` was the undocumented sibling of the retained `build`; retired by
     ADR 0180, the skill + `code_correction_patch` flow is the only safeguard path.
5. **Generated views — flip, don't hand-edit.** Ensure the spec's `**Status:**` line reads
   `built · 2026-09-20 · ...` with the final test count, then run
   `uv run python scripts/spec_status_rollup.py --write` and `--check` — the ADR 0180 row lands in
   `architecture/09`, the spec row in `specs/README.md` / `not-built.md` / the unit catalog /
   CLAUDE.md §8. Also verify the ledger's generated entry index regenerates rather than hand-editing it.
6. **The full-suite test run — once, at the end of Mode B, after all tasks are over (owner's
   instruction):** `uv sync --extra dev --extra monitoring && uv run pytest`. Record before/after
   counts in the implementation log (baseline 691 passed).
7. **Close the loop.** Append the dated implementation-log entry (`docs/status/phase-b-implementation-log.md`,
   naming this stream `agent-context`) — per task file: steps done by number, each Evaluation
   Criterion met and by what signal, test counts, files touched, doc sections reconciled, the
   in-session decision (retire — recorded in ADR 0180), and where the next session starts. The
   stream ledger `docs/status/agent-context.md` already carries this spec's Mode A entry — **do not
   write a second diary entry there** (one entry, not two — ADR 0066).

## Evaluation Criteria

- **map/:** `grep -n "cmd_correct\|'correct'\`cmd_correct\`" docs/constitution/product/map/` shows no
  live-surface row for `correct` (only the retired-by-ADR 0180 mentions that name it as history);
  `grep -n "code_correction_pr" docs/constitution/product/map/` shows only mentions that name the
  type as retired by ADR 0180, none describing it as live.
- **architecture/ + product docs:** `grep -rn "code_correction_pr" docs/architecture/
  docs/product/` shows only retired-as-history mentions; no page describes `agent-cli correct` as a
  runnable path (`grep -rn "agent-cli correct" docs/architecture/ docs/product/
  claude_plugin/` → only retired-by-ADR 0180 mentions).
- **Plugin:** `claude plugin validate --strict claude_plugin` → **exit 0**; the SKILL.md
  frontmatter `description` is byte-identical to its pre-edit value (`git diff` shows no frontmatter
  change); `uv run python scripts/render_agent_rules.py --check` → **exit 0**.
- **Generated views:** `uv run python scripts/spec_status_rollup.py --check` → **exit 0**;
  `architecture/09` lists ADR 0180; CLAUDE.md §8's table and `specs/README.md` show phase-b/52
  `built`.
- **The suite:** `uv run pytest` → **exit 0**, count recorded before and after; expected at close
  **689 passed** (691 baseline minus the two deleted `cmd_correct` tests) — if the real count
  differs, report the difference and why rather than absorbing it.
- **The log:** `docs/status/phase-b-implementation-log.md` has one dated entry naming steps,
  criteria signals, counts, files, reconciled sections and the ADR-carried decision; exactly one
  diary entry exists across the ledgers for this spec's build (the implementation log — the Mode A
  entry already in `agent-context.md` is the decision session's, not this one's).
