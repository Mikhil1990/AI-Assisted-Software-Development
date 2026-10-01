# Spec Plan: The spec carries a checkable list — each risk names the criterion that checks it, and the test-coverage card shows each criterion with its cases

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U46** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0240](../../../../decisions/0240-a-named-risk-is-checked-by-an-acceptance-criterion-written-in-the-same-analysis-reply.md)
(a named risk is checked by an acceptance criterion, written in the same Analysis reply) · amends
[0208](../../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §2.
**Status:** `partial` · 2026-10-01 · unit U46 · both sessions built, uncommitted, no migration, no new test (`tasks/01` session A; `tasks/02` session B, SPA only, `npm run build` exit 0, criteria 1–6 verified on a local stack). **Open:** the owner demo (`tasks/02` criterion 7, waits for a deploy the owner asks for) and the full `uv run pytest` (owner runs it; baseline 691). **Not verified:** a live `serve` + `submit-plan` and a real model's reply (session A), Postgres, the Sign *button* click (Sign was proven through the `/approve` route it calls).
**Request:** [08-spec-carries-checkable-list](../../../requests/08-spec-carries-checkable-list/request.md)

This spec moves the whole of request 08's scenario: *"I open a request whose spec named risks. The spec
card lists its acceptance criteria. Each risk on the risks card says which criterion checks it. Once the
test plan is drafted, its sign-off card shows every criterion with its test cases, and says plainly when a
criterion has none."*

The contract is request 08's [contract.md](../../../requests/08-spec-carries-checkable-list/contract.md):
C1–C7 and acceptance rows A1–A8, N1–N5. Nothing here re-decides it.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` | none | the Analysis reply gives every risk a `criterion` number, checked against the criteria list; the QE prompt makes every criterion case's `source` start with "Acceptance criterion N"; a Claude Code direct submit stores the spec's `## Acceptance Criteria` list |
| B | `tasks/02` | none | §11 says "checked by criterion N" (or "no criterion") for each spec-writing risk; both test-plan views on the request page show each criterion with its cases, "no test case yet" for an uncovered one, then "Other cases" |

Order is strict: A → B. Session A's Evaluation Criteria are verified and logged before session B starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. The owner runs the full suite once at the end
(owner preference). A session records the count it finds and says so if it differs. **No new test**
(K7).

**Deploy:** pushing to `main` deploys app.vyomgrid.com, never without the owner asking (K8). The demo
(`tasks/02` last criterion) runs after a deploy the owner asks for.

**Postgres:** no store function is added or changed. Everything rides existing payload JSON.

---

## Problem

Request 08's evidence, from a production snapshot taken 2026-10-01:

- The 10 `feature_spec` packets made 2026-09-22 → 09-25 store `acceptance_criteria: []`; the 9 made
  from 2026-09-27T21:17 on store 6–10 criteria (NME-1). The Claude Code direct submit still hard-codes
  `[]` (`agent_core/cli/native.py:500`), so the first Claude Code spec could never pass §12
  (`agent_monitoring/api/_helpers.py:1646`).
- Risks are stored as `{risk, why, source}` with no link to a criterion (`feature_planning.py:381-404`).
  Request `422e003c`'s signed spec kept both named risks, but no criterion checked the revoke risk, and
  the test plan mentioned it only inside case 9 (NME-3, NME-5).
- Every production test case's `source` already begins "Acceptance criterion N" (NME-5), but the
  test-plan card shows `cases` as a flat list (`Dossier.tsx:983-1008`, `Approvals.tsx:958-980`). No card
  shows a criterion with no case, or a risk with no criterion (NME-6).

## Decisions Required Before Implementation

All closed 2026-10-01 by request 08's contract (owner tick 2026-10-01, statement #6).

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Where the criteria come from, and the direct-submit path~~ | ~~C1 → VD1~~ |
| ~~2~~ | ~~A named risk becomes a criterion, a case, or both~~ | ~~C2 → ADR 0240; VD2–VD4~~ |
| ~~3~~ | ~~What "checkable" means and who sees a gap~~ | ~~C3 → VD5–VD7~~ |
| ~~4~~ | ~~Refuse, warn, or pass labelled~~ | ~~C4 → VD3, VD7, VD8~~ |
| ~~5~~ | ~~Old packets~~ | ~~C5 → VD9~~ |
| ~~6~~ | ~~Ledger corrections~~ | ~~C6 → correction-ledger entry 2026-10-01~~ |
| ~~7~~ | ~~Size~~ | ~~C7 → VD10~~ |

## Verified Decisions

- **VD1 — The direct submit parses the spec's list** (C1). Criteria still come from the Analysis run,
  unchanged. In `cmd_submit_plan` (`agent_core/cli/native.py:460`, body at `:495-501`), the hard-coded
  `"acceptance_criteria": []` becomes the result of the existing Analysis parser over the submitted spec
  text: import `ACCEPTANCE_CRITERIA_RE` and `_parse_acceptance_criteria` from
  `agent_core/agents/feature_planning.py` (`:328-329`, `:407`); when the regex finds the
  `## Acceptance Criteria` heading, the list is `_parse_acceptance_criteria(match.group(1))`, otherwise
  `[]`. The spec text is read once and used for both `spec_markdown` and the parse. Nothing else in the
  request body changes. A spec without the heading stores `[]`, and §12 stays unpassed, as today.
- **VD2 — The Analysis prompt asks for a criterion per risk** (C2, ADR 0240 §1). Only
  `ANALYSIS_SYSTEM_PROMPT`'s `## Risks` block (`feature_planning.py:164-168`) changes. Its line format
  becomes `"- <risk> — why: <why> — source: <source> — criterion: <N>"`, and it gains this sentence,
  verbatim:

  > Every risk you name must be checked by one of your acceptance criteria: <N> is that criterion's
  > number under `## Acceptance Criteria` (1 = the first). If none checks it yet, add one there.

  `DEFAULT_SYSTEM_PROMPT` (the all-in-one run), the Design prompt, `SHARED_RULES` and the
  `feature-planning` SKILL.md are unchanged.
- **VD3 — The parser keeps the number, and checks it** (C2, C4).
  - `_RISK_LINE_RE` (`feature_planning.py:323`) gains an optional trailing group
    `— criterion: <digits>`; the `source` group stops before it. A line without it matches exactly as
    today and yields `{risk, why, source}`.
  - `_parse_risks` (`:381`) adds `"criterion": int(...)` only when the group matched.
  - `_parse_plan_output` (`:600-623`), after both lists are parsed, removes `criterion` from any risk
    whose number is outside `1..len(acceptance_criteria)`, logging one warning naming the risk. The risk
    is kept. A risk is still dropped only when it has no `source` (ADR 0208 §2).
- **VD4 — Design carries both lists forward** (C2, ADR 0240 §2). Existing code: the Design branch of
  `agent_core/cli/plan_build.py:577-603` copies `acceptance_criteria` and `risks` from the admitted
  Analysis packet's payload. No edit; verified only.
- **VD5 — The QE prompt makes the prefix mandatory** (C3). The first bullet of `SHARED_RULES`
  (`agent_core/agents/qa_engineering.py:33`) gains this sentence, verbatim:

  > A case that tests an acceptance criterion begins its `source` with `Acceptance criterion <N>`, N
  > being that criterion's number in the spec's list (1 = the first).

  Then `uv run python scripts/render_agent_rules.py --write` and `--check` (ADR 0106). The
  `test_plan/system.md` generated block is never hand-edited. The `test_plan` payload keys stay
  `cases`, `coverage_notes`, `plain_summary`.
- **VD6 — The test-coverage card joins criteria and cases at render** (C3). One shared SPA component,
  `TestPlanByCriterion` (new file under `agent_monitoring/frontend/src/components/`), takes
  `criteria: string[]` and `cases`:
  - a case belongs to criterion N when its `source` matches `/^\s*acceptance criterion\s+(\d+)\b/i`
    and N is in `1..criteria.length` (criterion 1 never claims a case for criterion 10);
  - it lists every criterion in order — "Criterion N: <text>" — with its cases beneath;
  - a criterion with no case shows **"no test case yet"**;
  - every case that belongs to no criterion follows under **"Other cases"**;
  - with an empty `criteria`, it renders the case list exactly as today.

  The criteria are those of the newest `feature_spec` packet with `status === "signed"` on the request.
  The component replaces the flat case list in **both** places the request page renders
  `testPlan.cases`:
  - the §10 section panel (`Dossier.tsx:983-1008`);
  - `ApprovalCard`'s `test_coverage` Reveal (`Approvals.tsx:958-980`), which gains an optional
    `acceptanceCriteria?: string[]` prop. Dossier.tsx passes it at `:2650`; the Inbox passes nothing.

  No model, no new payload key.
- **VD7 — §11 says which criterion checks each risk** (C3, C4). `FeatureRiskLayer`
  (`Dossier.tsx:411`) takes an optional `criteria?: string[]`. Dossier.tsx passes the spec packet's
  `acceptance_criteria` for the spec-writing layer (`specRisks`, `:748-751`) only. Under each risk one
  line:
  - **"checked by criterion N"** when `criterion` is an integer in `1..criteria.length`;
  - **"no criterion"** otherwise (missing, out of range, or an empty list).

  The after-build layer (`buildRisks`, `:760-765`) gets no line. ADR 0208 §1's empty-state lines are
  unchanged. `FeatureRisk` (`types.ts:884`) gains `criterion?: number`. Every new string lives in
  `copy.ts` (`FEATURE_RISKS` at `:525`, `TEST_PLAN` at `:387`).
- **VD8 — Pass, labelled; never refuse** (C4). §12's rule (`_helpers.py:1646`) is untouched. The
  test-coverage card's Sign control is not conditioned on coverage. Signing stays the human's call
  (ADR 0035; surfaced, not enforced — ADR 0039).
- **VD9 — No backfill** (C5). The 10 packets with `[]` stay as stored.
- **VD10 — Size** (C7). One ADR (0240), no migration, two Mode B sessions. Every change rides
  `feature_spec.acceptance_criteria`, `feature_spec.risks[]` and `test_plan.cases[].source`.
- **VD11 — Claude Code's direct submit keeps the list and the risks** (owner 2026-10-01, request 08
  statement #13: "Skill asks + loose parse (Recommended)"; review #14/#15). `feature-planning` SKILL.md Step 3
  asks for `## Acceptance Criteria` (one criterion per bullet) and `## Risks` (each line ending
  `— criterion: <N>`). `submit-plan` parses the spec file with the hosted reply's own parser
  (`feature_planning.parse_criteria_and_risks`): any heading case, `-`, `*` or `1.` bullets, risks kept with an
  in-range `criterion` and sent as `feature_spec.risks`. A file with neither sends `[]` and no risks. Plugin 0.6.17.

## Existing System Fit

- **Reused:** `_parse_acceptance_criteria` and `ACCEPTANCE_CRITERIA_RE` for the direct submit; the
  Design carry-forward in `plan_build.py`; `SHARED_RULES` → `render_agent_rules.py` for the QE prompt;
  `FeatureRiskLayer`; `latestFeatureSpecPacket`'s packet list.
- **New:** one SPA component (`TestPlanByCriterion`) and its copy strings. No module, route, table,
  column, packet key or model call.
- **Changed:** `feature_planning.py`, `qa_engineering.py` (+ rendered `test_plan/system.md`),
  `native.py`, `Dossier.tsx`, `Approvals.tsx`, `types.ts`, `copy.ts`, `map/04`, `map/05`.

## Blast radius

- **Prompts:** the Analysis and QE prompts change text, so `effective_prompt_hash` moves for both
  (expected). The all-in-one and Design prompts do not.
- **Risk parsing:** `_parse_risks` serves every planning phase. A line without `— criterion:` must parse
  byte-for-byte as before (Review Note 1).
- **Direct submit:** Claude Code submits with an `## Acceptance Criteria` heading now store a list,
  which can make §12 passable for them.
- **Request page:** the §10 panel and the request-page `test_coverage` card change their case list
  layout; the Inbox card is unchanged.
- **Not touched:** §12's pass rule, `pr_goal_review.py`, `packet_types.py`, baseline §11, the hosted QE
  job's own `risks`.

## Review Notes — regressions that pass a naive reading of the criteria

1. **`_RISK_LINE_RE`'s `source` group is greedy** (`(.+)$`). Left alone it swallows
   `— criterion: 2` into `source`. Split the group in the regex; never strip the text afterwards.
2. **The range check needs both lists.** It belongs in `_parse_plan_output`, after
   `acceptance_criteria` is parsed, not in `_parse_risks`.
3. **Two views render the test plan's cases on the request page** (the §10 panel and `ApprovalCard`).
   Changing one leaves the other flat, and A6 is not met.
4. **"Acceptance criterion 1" must not claim a case for criterion 10.** Use the word boundary in VD6's
   pattern, and compare numbers, not prefixes.
5. **The QE prompt's rules block is generated.** Edit `SHARED_RULES`, then `--write`; a hand edit is
   overwritten and fails `--check`.
6. **After-build risks get no criterion line.** Passing `criteria` to the after-build layer would
   label every QE risk "no criterion".
7. **`map/04` names the risk shape twice** — the `FeaturePlanResult` row (`:51`) and the U21 risks
   paragraph (`:955-968`). Both gain `criterion`. `map/05`'s `submit-plan` row notes the parsed criteria.

## Boundaries and deferrals (recorded, not decided here)

- Backfilling old packets (C5).
- The PR goal review's own judging (ADR 0230 unchanged; it already reads the criteria).
- Risks the hosted QE writes after the build: informational, no criterion (ADR 0240 §6).
- Requests 06 (B1) and 07 (B2).
- Whether the `feature-planning` SKILL.md tells Claude Code to write an `## Acceptance Criteria` heading
  in its spec is **not in the contract** (C1 says only that a spec without the list stores `[]`). Sent
  back to the decider; this spec does not edit the SKILL.md.

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C2 | A1 | `tasks/01` | 1 |
| C2, C4 | A2 | `tasks/01` | 2 |
| C2 | A3 | `tasks/01` | 3 |
| C1 | A4 | `tasks/01` | 4 |
| C3, C4 | A5 | `tasks/02` | 1 |
| C3, C4 | A6 | `tasks/02` | 2 |
| C3 | A7 | `tasks/02` | 3 |
| Scenario | A8 | `tasks/02` | 7 |
| No-break | N1 | `tasks/02` | 4 |
| No-break | N2 | `tasks/01` | 5 |
| No-break | N3 | `tasks/01` | 6 |
| No-break | N4 | `tasks/01` | 7 |
| No-break | N5 | `tasks/02` | 5 |

13 rows, matching the contract's 13 acceptance rows (A1–A8, N1–N5).

## Constitutional Alignment

- No new service, datastore, table, column, route or packet key (N9), and no migration.
- The product-shape change (a risk names its criterion) is carried by ADR 0240 (K1).
- Only a human decision ratifies (ADR 0035): no coverage gap blocks a sign-off.
- Behavioural rules are authored once and rendered (ADR 0106).
- No new test (K7).
