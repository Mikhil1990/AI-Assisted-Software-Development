# Task 07 — the level-1 decision gate and the version-stamped per-repo hand-off

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1/§2/§3 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0094 **§1** (the brain orchestrates level 2 and never performs it), **§2** (a gate on the
  front of the existing dossier flow, **a human sits in every one**, no new session kind), **§3** (the
  hand-off is a **stored** document stamped with the §05 version) and **§7** (two mandatory
  touchpoints — this is the first).
- Read the spec's Review Notes **3**, **8**, **9** and **13**. Three of them are about this task.
- **Tasks 03, 05 and 06 must be done first.**
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read: the dossier open path (`cmd_open_dossier`, the create route, `_maybe_open_closing_gate`);
  `list_seams_with_consumers` and the roster store functions; `add_dossier_touches`;
  `create_section_ratification_approval` as the shape a new gate follows;
  `agent_monitoring/frontend/src/pages/Dossier.tsx`.
- **This is not a new session kind and not a new work object.** It is a gate at the front of the
  dossier that already exists.
- **Level 1 never self-answers**, and never reads a repository's code index (Review Notes 8 and 9).

## Steps

1. **The level-1 query is a join, and nothing else.** A pure function over `product_blocks`,
   `product_seams`, `seam_consumers` and `block_realizations` for one `product_id`, given a feature
   description, returning: touched blocks, touched seams, the connections that realize them, the
   seam contracts each connection must honour, and the accountable persona per touched section. It
   reads **no** codebase map and **no** repo file path. It is bounded by block count.
2. **Over-inclusive, deliberately.** When the mapping is ambiguous, return **more** blocks, not fewer,
   and say the answer is over-inclusive. Level 2 filters it in the repo. An exact-but-wrong answer is
   the failure mode; an imprecise-but-complete one is the design.
3. **Unknown consumers degrade the answer.** Any touched seam with an `evidence='unknown'` consumer
   row makes the level-1 output carry **`unknown consumers — human check`** for that seam. It must
   never render as *no consumers* (Review Note 3), and the fact is carried through into the hand-off.
4. **The gate.** `POST /api/dossiers/{id}/level-1` opens a **`level_1_decision`** approval on the
   existing `approvals` table (`patch_data` carries the computed dispatch), assigned from the
   dossier's `claims_json`. **It is always opened; there is no confidence branch, no auto-approve, no
   "simple feature" shortcut.** A dossier may not proceed to hand-offs until it resolves.
5. **On approval, write `predicted` touches** — one `dossier_touches` row per touched block, seam and
   section, `kind='predicted'`, `source` naming level 1.
6. **Cut the hand-offs, and store them** — one `dossier_handoffs` row per affected
   `repo_connection_id`, through `put_dossier_handoff` (the table exists; `tasks/06` created it).
   Each document carries: the repo's slice, the seam contracts it must honour with their owners and
   consumer states, and **the `baseline_sections` `version` of `"05"` it was cut from**, in the row's
   `section_05_version` column. It is written **once, at approval**, and read thereafter — never
   regenerated on read, and `put_dossier_handoff` refuses to overwrite (Review Note 13).
7. **`GET /api/dossiers/{id}/handoffs/{connection_id}`** returns the stored document verbatim,
   including its §05 version stamp.
8. **SPA.** `Dossier.tsx` renders the level-1 gate and, once resolved, the per-repo hand-offs with
   their version stamp and any `unknown consumers — human check` markers.
9. **Docs.** `map/03-runtime-flows.md` gains the level-1 flow; `docs/architecture/06-runtime-view.md`
   **only if** the scenario's story changed for a reader, not merely its wiring.

## Evaluation Criteria

- The level-1 function called on a fixture product returns the blocks/seams/connections implied by the
  roster, and a test asserting it opens **no** file and touches **no** codebase map passes (stub the
  code-index accessor and assert zero calls).
- Given an ambiguous feature description, the returned block set is a **superset** of the minimal
  correct answer, and the response flags itself over-inclusive.
- A touched seam with one `evidence='unknown'` consumer makes the level-1 response and the hand-off
  both contain `unknown consumers — human check`; `grep`ping either for `no consumers` finds nothing.
- Every level-1 call opens a `level_1_decision` approval — there is **no** input, feature size, or
  configuration under which it resolves itself. A test that tries every branch and asserts an approval
  row exists each time.
- Resolving the gate writes exactly one `predicted` `dossier_touches` row per touched target, and a
  second resolve is idempotent.
- The hand-off for connection X, fetched twice with a §05 version bump in between, returns the
  **same** stored `dossier_handoffs` row with the **original** `section_05_version` both times, and a
  second level-1 approval on the same dossier does not overwrite it.
- The number of mandatory human stops in a feature's normal path is **two** — the level-1 gate and the
  close-time drift check (`tasks/09`). No third unconditional gate exists; assert the dossier's gate
  set is unchanged from `tasks/06`.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Level 2 in any form — the brain never decides inside a repo. The `seam_change` callback (`tasks/08`).
`actual` touches and the counter (`tasks/09`). Any repo-to-repo message path.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it —
Steps, criteria and signals, pytest before/after, files touched, `map/03` updated, and where
`tasks/08` starts. **No fourth migration** — `dossier_handoffs` was created by `tasks/06`; if you find yourself
reaching for `alembic revision`, stop and report it. No stream-ledger entry, no `direction-wedge.md`
line.
