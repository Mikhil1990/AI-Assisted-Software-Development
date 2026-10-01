# Contract — request 08

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-01 · **Statements covered:** #1–#3

## Scenario (decider proposed — owner ticked 2026-10-01, #6)

- **Scenario:** "I open a request whose spec named risks. The spec card lists its acceptance criteria. Each
  risk on the risks card says which criterion checks it. Once the test plan is drafted, its sign-off card
  shows every criterion with its test cases, and says plainly when a criterion has none." ☑ (owner 2026-10-01, #6)
- **Shown on:** app.vyomgrid.com after deploy → a request page → the spec card (§03), the risks card (§11),
  the test-coverage sign-off card; plus `agent-cli` output for Walk 6. ☑ (owner 2026-10-01, #6)
- **Walk:** (1) a request whose Analysis names ≥2 risks: §11 shows each with "checked by criterion N";
  (2) its spec card lists the criteria; (3) after the build and the test-plan draft, the test-coverage card
  shows each criterion with its cases; (4) a criterion with no case shows "no test case yet", and the card
  can still be signed; (5) a request with no risks: §11 shows the existing "filled in when its spec is
  written" line, and the criteria and test-coverage cards behave as in 2–3; (6) a Claude Code submit of a
  spec with an `## Acceptance Criteria` list stores that list, and §12 can pass. ☑ (owner 2026-10-01, #6)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | **Criteria come from the Analysis run, as today.** No change there. The Claude Code direct submit **is in scope**: instead of the hard-coded `[]`, it fills `acceptance_criteria` by running the existing Analysis parser over the submitted spec's `## Acceptance Criteria` list. A spec without that list still stores `[]`, so §12 stays unpassed as today. | NME-1: all 9 packets since 2026-09-27T21:17 carry 6–10 criteria; 0 came from the direct submit, which still writes `[]` (KNOWN `native.py:500`). Claude Code is a first-class submit surface (CLAUDE.md §8, ADR 0149). | Leaving direct submit out because it has 0 uses: the first Claude Code spec would arrive with no list and could never pass §12. | VD |
| C2 | **A named risk becomes an acceptance criterion, written by Analysis in the same reply.** Every risk entry gains `criterion`: the 1-based number of the criterion that checks it. Design carries both lists forward verbatim (ADR 0221). The test-plan case then follows from the criterion through the existing "every case names its criterion" rule (KNOWN `test_plan/system.md:11`). No new model call, and nothing is written back to baseline §11 (ADR 0208 §2–§3). | NME-3: both of #15's risks were stored, but no criterion checked the revoke risk, and the test plan covered it in one sentence (NME-5). The PR review reads criteria only (ADR 0230). | A test-plan case only: it comes after the build, it is not on the signed spec, and the PR review would never see it. Both: the case already follows from the criterion, so it would be a duplicate. | **ADR**: amends ADR 0208 §2's risk-entry shape (`{risk, why, source}` gains `criterion`). Not a new packet key (K1 noted) |
| C3 | **"Checkable" means each criterion has a test case, shown on the test-coverage sign-off card** (owner: QA, ADR 0212 table). The card joins the signed spec's criteria with the test plan's cases: a case belongs to criterion N when its `source` begins "Acceptance criterion N". The card shows each criterion with its cases, then "Other cases". This is a deterministic join of stored fields at render, with no model and no new key. The QE prompt makes that prefix mandatory. §11 shows "checked by criterion N" per risk (C2). | NME-5: 10/10 production cases already begin with that prefix. NME-6: no card today shows a criterion with no case. | Gap shown in the PR goal review: that changes another workflow, and it judges the PR, not the plan. Gap on §12: no test plan exists yet at that point. A `criterion` field on each case: amends ADR 0200's kept `cases` shape for something the prefix already carries. | VD |
| C4 | **Pass, labelled; never refuse.** §12 still passes only with a non-empty list (KNOWN `_helpers.py:1646`). A risk whose `criterion` is missing or out of range is kept, and shown "no criterion". It is never dropped: ADR 0208 drops only a risk with no source. A criterion with no case shows "no test case yet". Signing stays the human's call (ADR 0035). | ADR 0201 fails open with a visible marker. ADR 0039: surfaced, not enforced. | Refusing the sign-off: a model's miss would block a human decision and add a new gate rule. A log-only warning: the signer never sees it. | VD |
| C5 | **Old packets:** no backfill. The 10 packets from 2026-09-22–25 with `[]` stay as stored. | Nothing re-reads them as live work. | Re-parsing old prose: guesswork on signed content. | VD |
| C6 | **Corrections to the ledger (writer, dated line).** #14 holds for packets before 2026-09-27 only (NME-1). #15's risks were stored as risks; it is the criterion and the test that were missing (NME-3, NME-5). | ev CONFLICTING, NME-1/3/5 | Leaving #14 reading as current | ledger |
| C7 | **Size:** one spec, one ADR (C2), no migration, two Mode B sessions. Session A: prompts, the parser and the direct submit. Session B: the two cards. | Every change rides existing payloads. | A new packet key or table | VD |

## Steps and acceptance criteria

| Step | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| S1 risks get a criterion; direct submit keeps the list | Walk 1, 2, 6 | A1 | The Analysis prompt asks for one criterion per risk and a `criterion` number on each risk | grep of the Analysis prompt text |
| | | A2 | On a stub-model Analysis run whose reply has 2 risks, each stored risk carries a `criterion` that is within range | the run's `feature_spec` payload: `risks[*].criterion` ∈ 1..len(`acceptance_criteria`) |
| | | A3 | Design copies `acceptance_criteria` and `risks` (with `criterion`) byte-for-byte | Analysis vs Design packet: both keys equal |
| | | A4 | Direct submit of a spec with a 3-item `## Acceptance Criteria` list stores 3 criteria; one without the list stores `[]` | `agent-cli` submit twice → packet `acceptance_criteria` length 3, then 0 |
| S2 the cards | Walk 1–5 | A5 | §11 shows "checked by criterion N" per risk, and "no criterion" for a risk with none | browser on Shown on |
| | | A6 | The test-coverage card lists each criterion with its cases, then "Other cases"; an uncovered criterion shows "no test case yet" and Sign still works | browser on Shown on, with a test plan that leaves one criterion uncovered |
| | | A7 | A request with no risks: §11 shows ADR 0208's existing empty line; the other cards behave as in A6 | browser on Shown on |
| No-break | — | N1 | §12's pass rule, the PR goal review and the `feature_spec` required fields are unchanged | `git diff` on `_helpers.py` §12 rule, `pr_goal_review.py`, `packet_types.py`: empty |
| | | N2 | No new model call: Analysis and QE each still make one call per run | count of LLM calls in a stub run, before = after |
| | | N3 | `test_plan` payload keys stay `cases`, `coverage_notes`, `plain_summary` | stub `qe-draft` packet key set, before = after |
| | | N4 | All-in-one `plan` and `level-2` without risks still write the same keys; no migration | key set before vs after; `git diff` adds no migration |
| | | N5 | Nothing writes to baseline §11 | grep: no write to section 11 in the changed files |
| Demo | the scenario | A8 | The owner walks 1–6 | demo on Shown on |

## Out of scope

- Backfilling old packets (C5).
- The PR goal review's own judging (ADR 0230 is unchanged; it already reads the criteria).
- Risks the hosted QE writes after the build (ADR 0208 §2, layer 3): they stay informational and get no criterion.
- B2's questions and recommendations (request 07), and B1's context bundle (request 06).
