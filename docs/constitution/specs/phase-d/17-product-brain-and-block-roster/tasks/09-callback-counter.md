# Task 09 — the callback counter and the close-time drift check

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §5/§6/§7 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0094 **§5** (the benchmark is callbacks **and** predicted-vs-actual — never one alone, and
  it is a **measurement, never a gate**), **§6** (the code wins the text; the person who signed is
  always asked; only their *"something wrong"* scores) and **§7** (this is the second and last
  mandatory human touchpoint). Read [ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
  and [ADR 0006](../../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) —
  they are why this is deterministic and why it may not govern anything.
- Read the spec's Review Notes **7** and **1**.
- **Tasks 06, 07 and 08 must be done first.** This task adds **no migration** and **no stored score**.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- **The benchmark computes at request time from `approvals` and `dossier_touches`.** A score column,
  a cached aggregate, or a nightly job is a defect — and a periodic poller is forbidden outright
  ([ADR 0068](../../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
  prohibition applies to everything in this unit).

## Steps

1. **Write `actual` touches at close.** When a dossier closes, record one `dossier_touches` row per
   block, seam and section the work really reached, `kind='actual'`, `source` naming the close. Derive
   it from what the runs and the seam changes actually touched — never by copying the `predicted` set,
   which would make the comparison vacuous.
2. **Compare, and ask.** When `actual ≠ predicted` (either direction — an unpredicted target or an
   unreached prediction), open **one** approval per affected section, assigned to **whoever signed
   that section** (`approvals.resolved_by` on its `section_ratification` row; fall back to the
   dossier's `claims_json` for the section's accountable persona; then to the org admin, ADR 0045
   tier 1b), carrying the plain question: *"we expected X, the code did Y — fine, or is something
   wrong?"* with the two sets rendered.
3. **The code wins the text regardless of the answer.** The section's derived text follows reality
   through the ordinary re-derivation path; the human's answer decides only whether this counts as a
   miss. Nothing here writes section text and nothing reverts a derivation.
4. **Only a human-classified "something wrong" scores.** Store the classification on that approval's
   resolution. An unresolved drift question counts as **neither** a miss nor a success — it is
   pending, and the benchmark reports it as such rather than assuming.
5. **`GET /api/products/{product_id}/benchmark`** — computed at request time, no cache:
   - **callbacks per feature**: `seam_change` approvals grouped by raising `dossier_id`, over closed
     dossiers in the window;
   - **the unknown-consumer sub-tally**: the subset whose `patch_data` carries `tasks/08`'s causation
     flag — reported separately because it is the number that should fall fastest;
   - **predicted-vs-actual per feature**: matched, unpredicted and unreached counts, plus the
     human classification (`fine` / `something wrong` / `pending`);
   - **the joint reading, stated in the response**: low callbacks **with** `predicted ≈ actual` is
     success; low callbacks **with** `predicted ≠ actual` is silent drift. Do not emit a single
     collapsed score — the whole point of the second signal is that one number hides the failure.
6. **It gates nothing.** No threshold, no warning banner, no blocked dossier, no "score too low"
   branch, anywhere. Grep your own diff for one before you finish.
7. **SPA.** A read-only benchmark panel on the product/workspace surface showing the two signals side
   by side and the pending count. No configuration, no target, no traffic-light.
8. **Docs.** `docs/status/agent-context.md` is the diary (Close the loop). `map/05-surface-map.md`
   gains the route. `docs/vision/the-product-brain.md` § *The benchmark* gains a line saying it is now
   measurable, and § *Still Mode A* is struck — this unit closes it.

## Evaluation Criteria

- A closed dossier with three `predicted` and three matching `actual` touches, and zero `seam_change`
  approvals, reports zero callbacks and a full match; the response text distinguishes this from the
  same zero-callback case with a mismatched `actual` set.
- A closed dossier whose `actual` set omits one predicted block and adds one unpredicted seam opens
  exactly one drift approval per affected section, assigned to the section's signer, and the benchmark
  reports it `pending` until resolved — counted as neither miss nor success.
- Resolving that approval as *"fine"* leaves the miss count unchanged; resolving it as *"something
  wrong"* increments it. No other input changes the miss count.
- The section's text follows the re-derivation regardless of which way the human answered — assert the
  `baseline_sections` row is identical in both branches.
- Two `seam_change` callbacks on one dossier, one flagged unknown-consumer-caused, report
  `callbacks == 2` and `unknown_consumer_callbacks == 1`.
- `grep -rniE "threshold|score_limit|too low|block(ed)?_(by|on)_(score|benchmark)"` over the benchmark
  module and the dossier flow returns nothing; no dossier, gate or run is refused on any benchmark
  value.
- `git diff --stat` shows **no** new migration and no new column anywhere; the benchmark endpoint
  issues its queries at request time (assert two consecutive calls after a new `seam_change` row
  reflect it immediately, with no invalidation step).
- No scheduler, cron, thread or polling loop is added.
- The unit's total is **exactly three** migrations (`0040`, `0041`, `0042`) and **exactly four** new
  tables plus `dossier_touches` and `dossier_handoffs`; `alembic heads` shows one head.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Any use of the benchmark to change behaviour. Any stored or cached score. Any third mandatory human
touchpoint. Unit **D9**'s repo profile.

## Close the loop

**This is the last task of the unit.** One dated entry in
`docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it — Steps, criteria and
signals, pytest before/after, files touched, `map/` rows, and anything you could not verify, named
individually. Then flip the spec-plan's `**Status:**` line to `built` with the date, unit and final
test count, and run `uv run python scripts/spec_status_rollup.py --write` — **never hand-edit
`specs/README.md`, `not-built.md`, `unit-catalog.md` or `CLAUDE.md` §8.** Reconcile
`docs/vision/the-product-brain.md` (§ *Still Mode A* is closed by this unit) and
`docs/roadmap/unit-catalog.md`'s D8 prose section. No stream-ledger entry, no `direction-wedge.md`
line — direction did not change; this unit builds a direction already decided.
