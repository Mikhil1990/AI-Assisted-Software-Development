# Task 02 — The risks card and the test-coverage card

**Spec:** [phase-b/89](../spec-plan.md) · VD6–VD8 · contract rows A5–A8, N1, N5 · session B · no migration

## ⚠️ Before you start

- Confirm `tasks/01` is logged verified in `docs/status/phase-b-implementation-log.md`. If any of its
  criteria is open, stop and say which.
- Read VD6–VD8 and Review Notes 3, 4 and 6.
- **The join is done at render, by code.** No model, no new payload key, no server change.
- **Both views of the test plan on the request page change** — the §10 panel and the request-page
  `test_coverage` card (Review Note 3). The Inbox card is not touched.
- **Nothing refuses.** A criterion with no case, or a risk with no criterion, is labelled; Sign works
  as before (ADR 0035, ADR 0039).
- Verify on a local stack (scratch SQLite, `agent-cli serve`, built SPA, Playwright) as phase-b/87
  session B did. Seed the packets and the test plan directly; screenshot each browser criterion into
  the implementation log.
- No new test (K7). No commit (K8).

## Steps

1. `agent_monitoring/frontend/src/types.ts:884`: `FeatureRisk` gains `criterion?: number`.
2. `agent_monitoring/frontend/src/copy.ts`: add to `FEATURE_RISKS` (`:525`) `checkedBy: (n: number) =>
   \`checked by criterion ${n}\`` and `noCriterion: "no criterion"`; add to `TEST_PLAN` (`:387`)
   `criterionLabel: (n: number) => \`Criterion ${n}\``, `noCaseYet: "no test case yet"` and
   `otherCases: "Other cases"`.
3. New `agent_monitoring/frontend/src/components/TestPlanByCriterion.tsx` per VD6 (Review Note 4): the
   case → criterion pattern, each criterion with its cases, "no test case yet", then "Other cases";
   the plain list when `criteria` is empty.
4. `agent_monitoring/frontend/src/pages/Dossier.tsx`:
   - compute the criteria once from the newest `feature_spec` packet with `status === "signed"`;
   - the §10 panel (`:983-1008`) renders `TestPlanByCriterion` in place of its flat case list;
   - pass the criteria to `<ApprovalCard … acceptanceCriteria={…}>` (`:2650`);
   - `FeatureRiskLayer` (`:411`) takes optional `criteria` and renders VD7's line under each risk; pass
     the spec packet's `acceptance_criteria` to the spec-writing layer only (`:748-751`), never the
     after-build layer (Review Note 6).
5. `agent_monitoring/frontend/src/pages/Approvals.tsx`: `ApprovalCard` (`:309`) gains the optional
   `acceptanceCriteria?: string[]` prop; the `test_coverage` Reveal (`:958-980`) renders
   `TestPlanByCriterion` with it (empty when absent).
6. Build the SPA.
7. Append the session's entry to `docs/status/phase-b-implementation-log.md`. Flip the spec's Status
   to `built` only when every criterion of both task files is recorded verified; otherwise `partial`,
   naming what is open.

## Evaluation Criteria

On the local stack unless named otherwise.

1. **(A5)** §11 shows "checked by criterion N" per risk, and "no criterion" for a risk with none.
   Seed a request whose signed `feature_spec` has 3 criteria and 3 risks: `criterion: 1`,
   `criterion: 3`, and one with no `criterion`. Screenshot §11: "checked by criterion 1", "checked by
   criterion 3", "no criterion". A seeded after-build risk on the same request shows no such line.
2. **(A6)** The test-coverage card lists each criterion with its cases, then "Other cases"; an
   uncovered criterion shows "no test case yet" and Sign still works. Seed a test plan on that request
   with cases sourced "Acceptance criterion 1", "Acceptance criterion 1", "Acceptance criterion 3" and
   "Spec section Scope", leaving criterion 2 uncovered. Screenshot both the §10 panel and the
   request-page `test_coverage` card: criterion 1 with two cases, criterion 2 with "no test case yet",
   criterion 3 with one case, then "Other cases" with the scope case. Click Sign as the QA owner and
   paste the approval row now `approved`.
3. **(A7)** A request with no risks: §11 shows ADR 0208's existing empty line; the other cards behave
   as in A6. Seed a second request whose signed spec has criteria and no `risks`, and a test plan.
   Screenshot §11 showing "Risks for this feature are filled in when its spec is written, and again
   after it is built." and the spec card (§03) listing the criteria, and the test-coverage card
   grouped as in criterion 2.
4. **(N1)** §12's pass rule, the PR goal review and the `feature_spec` required fields are unchanged.
   `git diff HEAD -- agent_core/cli/pr_goal_review.py agent_monitoring/packet_types.py` prints nothing,
   and `git diff HEAD -- agent_monitoring/api/_helpers.py` shows no change to the §12 rule
   (`:1646`) — paste both.
5. **(N5)** Nothing writes to baseline §11. Across every file this spec changed (list them from
   `git diff --name-only`), `grep -n "upsert_baseline_section\|section_key.*\"11\"\|baseline" <files>`
   finds no new write; paste the grep and the empty diff hunks.
6. `npm run build` (`tsc -b && vite build`) in `agent_monitoring/frontend` exits `0` with no
   TypeScript errors.
7. **(A8)** The owner walks 1–6 — demo on Shown on. After a deploy the owner asks for, on
   app.vyomgrid.com, the owner walks the six steps of request 08's
   [contract § Scenario](../../../../requests/08-spec-carries-checkable-list/contract.md): two risks each
   "checked by criterion N"; criteria on the spec card; each criterion with its cases; an uncovered
   criterion labelled and still signable; a request with no risks; a Claude Code submit keeps its list
   (`agent-cli` output, §12 can pass). Record it as a demo row in request 08's *Checks and
   corrections* table.
