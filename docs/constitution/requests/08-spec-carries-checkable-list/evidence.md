# Evidence — request 08

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-01 · **By:** Claude Code · claude-sonnet-5-5

Scope: Section B group B3 (findings #14 and #15, [product-brain-and-repo-docs-correction.md:76-79,166](../../../status/product-brain-and-repo-docs-correction.md)). The request folder was created by the evidence worker with this file only; `request.md`, `statements.md`, `contract.md` are the opener's and decider's to add. No production snapshot was taken (see UNKNOWN). B2 (request 07) was mid-session and its files were not touched.

## SCENARIO TODAY

Against the decider's proposed scenario (request.md), using request `422e003c`, the run behind #14/#15.

| Scenario step | What happens today | `path:line` |
|---|---|---|
| The spec card lists its acceptance criteria | Signed packet `155e27e6` stores `acceptance_criteria: []`; the 7 criteria are only in the spec prose. Packets from 2026-09-27T21:17 on do carry the list. | prod `packets` (NME-1, NME-2); `PacketContents.tsx:32` |
| Each risk says which criterion checks it | Risks are stored as `{risk, why, source}`, with no link to a criterion; §11 shows them as a list | prod `155e27e6.risks` (NME-3); `Dossier.tsx:744-765` |
| The test-plan sign-off card shows every criterion with its cases | The card shows `cases` only; each case's `source` names "Acceptance criterion N" in text, and nothing joins them | prod `0880a073` (NME-5); `PacketContents.tsx:45-46` (NME-6) |
| It says plainly when a criterion has none | No card shows an uncovered criterion or a risk without a criterion | NME-6 |

## KNOWN

- Finding #14 (2026-09-30): "`acceptance_criteria: []`; the criteria exist only in the spec's prose, so the test plan and the PR review have no list to check against." — `docs/status/product-brain-and-repo-docs-correction.md:76-77`
- Finding #15: the spec named the closed-app exactly-once risk and the revoked-permission risk, then dropped both. — `docs/status/product-brain-and-repo-docs-correction.md:78-79`
- B3 estimate in the ledger: evidence shared, Mode A 1, Mode B 1–2. — `docs/status/product-brain-and-repo-docs-correction.md:166`
- The full-run planning prompt had no `## Acceptance Criteria` heading, so a full run's `result.acceptance_criteria` was always `[]`. — `docs/status/phase-b-implementation-log.md:14722`
- Hosted `level-2` now runs the Analysis phase, "the full run writes no acceptance criteria". — `agent_core/cli/plan_build.py:905-909`
- That change is spec phase-b/83 (U40, ADR 0221), `built`, committed `8eb519f`, deployed 2026-09-28; pytest not run. — `docs/constitution/specs/phase-b/83-*/spec-plan.md:8`
- The Analysis parser reads a `## Acceptance Criteria` list; a line without the `- ` marker is skipped with a warning. — `agent_core/agents/feature_planning.py:407-425`, `:600-623`
- The Analysis packet stores the criteria; the Design run copies them forward verbatim and writes only `spec_markdown`. — `agent_core/cli/plan_build.py:577-592`
- The direct submit path from Claude Code still hard-codes `"acceptance_criteria": []`. — `agent_core/cli/native.py:500`
- Section 12 (analysis) counts as passed only when the stored criteria list is non-empty. — `agent_monitoring/api/_helpers.py:1646`
- `feature_spec` packet type requires the fields `summary` and `acceptance_criteria`. — `agent_monitoring/packet_types.py:88`
- The PR goal review takes criteria from the latest signed `feature_spec` (else draft, labelled draft) and judges each one met / partly met / not met / can't tell; it reports `criteria_source` none, draft or signed. — `agent_core/cli/pr_goal_review.py:56-73`, `:185`; `docs/decisions/0230-*.md:41-43`
- The test-plan draft is given the whole spec payload as JSON. — `agent_core/agents/qa_engineering.py:224-227`
- The test-plan prompt requires every case to name the spec section or acceptance criterion it tests. — `agent_core/prompts/test_plan/system.md:11`, `:69`
- Neither `qa_engineering.py` nor the test-plan prompt contains a step that checks every criterion has a case (grep of both for a coverage check: none found). — `agent_core/agents/qa_engineering.py`, `agent_core/prompts/test_plan/system.md`
- Planning prompts allow an optional `## Risks` list of `{risk, why, source}`, only when grounded in incidents, touched blocks or the spec; omitted when nothing grounds one. — `agent_core/agents/feature_planning.py:48-50`, `:318-322`; ADR 0208 §2, `docs/decisions/0208-*.md:31-54`
- Risks are stored on the spec payload only when non-empty. — `agent_monitoring/plan_submissions.py:369-370`; `agent_core/cli/plan_build.py:594-603`
- The Design prompt says the spec's acceptance criteria are "grounded in the Analysis handover's acceptance criteria, not a new list". — `agent_core/agents/feature_planning.py:233-234`
- Past incidents may add "an extra acceptance criterion" in the spec plan. — `agent_core/agents/feature_planning.py:44-47`
- The test-plan draft has its own `risks` list, grounded in the diff, past incidents or a spec gap, each with a `source`. — `agent_core/prompts/test_plan/system.md:19`, `:73`
- No instruction in `feature_planning.py` or the test-plan prompt asks the model to turn a named risk into a criterion or a test case (grep of `feature_planning.py` and `test_plan/system.md` for risk→criterion wording: none found). — `agent_core/agents/feature_planning.py`, `agent_core/prompts/test_plan/system.md`

Production facts below come from a read-only snapshot, `uv run agent-cli proddb --keep-db`, 2026-10-01T09:14Z (digest `proddb-20261001T091422Z.md`, tables `packets` and `jobs`). They were added after the decider's NEED MORE EVIDENCE list, and each is tagged with its NME number.

- (NME-1) 19 `feature_spec` packets exist; the newest is 2026-09-28T12:35, none since the 2026-09-28 deploy. The **10 made 2026-09-22 → 09-25 all have `acceptance_criteria: []`**, and the **9 made from 2026-09-27T21:17 on all have 6–10 criteria**. 18 came from `level-2` (`_recycle_argv`) and 1 from `plan --phase design --analysis-packet-id` (cf1c33ec, 6 criteria). **0 came from the Claude Code direct submit** (`native.py:500`). Its producer never appears. The CONFLICTING item is settled: #14 is true for packets before 2026-09-27 and not for later ones.
- (NME-2) Finding #14's request is `422e003c` (ledger `product-brain-and-repo-docs-correction.md:20-22`). Its signed spec packet `155e27e6` (signed 2026-09-25) was made by `level-2` (a full run, before Analysis/Design split) and stores `acceptance_criteria: []`. The spec prose has a **Acceptance criteria.** list of 7.
- (NME-3) Packet `155e27e6` stores `risks` with 3 entries. It **holds both named risks**: "Exactly-once delivery for an SMS that arrives while the app is closed" and "SMS permission may be refused, or granted and later revoked". Each has `source` = a prose criterion (#2, #1). The third is "cannot be verified end-to-end in the build environment". So #15's risks were stored as risks. Nothing turned them into a stored criterion.
- (NME-5) There is 1 `test_plan` packet (`0880a073`, draft, dossier `422e003c`, 2026-09-29, the only `qe-draft` job). It has 10 cases. Each `source` cites a prose criterion by number, and **all 7 prose criteria have ≥1 case** (0 uncovered), even though the stored list was `[]`. The payload has no `risks` key. The closed-app exactly-once risk is covered at mapper level only (case 2 says the device half is not in the diff). The revoke risk is only a sentence inside case 9 ("verify that revoke path in the same session"). No PR-goal-review job exists in `jobs` (0 runs), and only 1 `qa-check` job ran.
- (NME-6) `PacketContents.tsx:32` shows `acceptance_criteria` as "Acceptance criteria" on the spec card (§03 via `Dossier.tsx:838`) and on the packet list (`:2502`). The test-plan card shows only `cases` (`PacketContents.tsx:45-46`) and nothing that maps cases to criteria. Risks show only on §11: spec-writing risks come from `feature_spec.risks` and after-build risks from the newest `test_coverage` brief append (`Dossier.tsx:744-765`). No card shows a criterion with no case, or a risk with no criterion.
- (NME-4) ADR 0217:128 and spec phase-b/77:33,71,121,170: Analysis writes summary, acceptance criteria and risks, and Design carries them forward verbatim. Neither rules that a risk becomes a criterion or a case. The thematic map in `docs/architecture/09-architecture-decisions.md` has no theme on acceptance criteria or test coverage (grep: none). ADR 0208 (risks) and ADR 0202/0230 (test plan, PR review) are the ones already listed.

## UNKNOWN

None open. The four earlier UNKNOWNs are resolved under KNOWN: production criteria since 2026-09-28 → NME-1; full planner vs Analysis for #14/#15 → NME-2; were #15's risks stored → NME-3; does an ADR or spec rule risks → criteria → NME-4.

## CONFLICTING

- Finding #14 says the criteria exist only in the spec's prose — `docs/status/product-brain-and-repo-docs-correction.md:76-77` · vs · hosted planning now stores Analysis criteria in the packet — `agent_core/cli/plan_build.py:587,905-909`. The ledger entry (2026-09-30) is dated before the 2026-09-28 deploy was checked against it; it has not been corrected.
  - **Resolved (NME-1):** #14 holds for the 10 packets made 2026-09-22 → 09-25. The 9 packets from 2026-09-27T21:17 on carry 6–10 criteria.

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.

- [x] NME-1 (contract rows C1, C4) — proddb: for every `feature_spec` packet created since 2026-09-28, how many carry non-empty `acceptance_criteria` vs `[]`, split by producer (level-2 Analysis→Design, all-in-one `plan`, Claude Code direct submit `agent_core/cli/native.py:500`)? Settles the CONFLICTING item.
  - **answered 2026-10-01** → KNOWN (NME-1)
- [x] NME-2 (C1) — proddb: the request behind findings #14/#15: its dossier id, which path produced its `feature_spec`, and that packet's stored `acceptance_criteria`.
  - **answered 2026-10-01** → KNOWN (NME-2)
- [x] NME-3 (C2) — proddb: that packet's stored `risks` — does it hold the closed-app exactly-once risk and the revoked-permission risk, or are they only in `spec_markdown`?
  - **answered 2026-10-01** → KNOWN (NME-3)
- [x] NME-4 (C2) — ADR 0217, spec phase-b/77 in full, and the thematic map in `docs/architecture/09-architecture-decisions.md` (acceptance criteria, risks, test plan, PR review): quote `path:line` for any ruling on risks becoming criteria or cases, or on which phase writes risks.
  - **answered 2026-10-01** → KNOWN (NME-4)
- [x] NME-5 (C3) — proddb: for test-plan drafts on requests whose spec has non-empty criteria, does every criterion have at least one case citing it? Count the criteria with none.
  - **answered 2026-10-01** → KNOWN (NME-5)
- [x] NME-6 (C3) — what the §12 sign-off card and the test-plan sign-off card show today about the criteria list and the risks (SPA `path:line`).
  - **answered 2026-10-01** → KNOWN (NME-6)
