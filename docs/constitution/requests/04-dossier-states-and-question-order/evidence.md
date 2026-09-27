# Evidence — request 04

Facts only, never decisions. Every item carries a `path:line` reference. Quotes of the owner go to
statements.md, not here.

**Gathered:** 2026-09-26 · **By:** Claude Code (Opus), in the Mode A session itself — the owner asked
for the session to ground its own claims, so no separate worker pass ran.

## SCENARIO TODAY

| Step | What happens today | `path:line` |
|---|---|---|
| A request's steps are listed | The sequence is keyed **by persona**: `SIGNOFF_STEPS = {persona: (kind, gate type, section)}`; the stored order is a list of persona keys in dossier meta | agent_monitoring/api/_helpers.py:1418-1430, :1439-1446 |
| Which step is live | `request_sequence` walks level-1 then the persona order; returns `resolved/live/upcoming/skipped` per persona | agent_monitoring/api/_helpers.py:1482-1562 |
| The build chain | `feature_spec_build`, `ui_review`, `feature_build_pr` and the closing gate are **not** steps in `request_sequence`; each opens from its own trigger | _helpers.py:1482-1562 (absent); plan_submissions.py:467; plan_build.py:940; _helpers.py:3850 |
| The plan-ready gate opens | `feature_spec_build` opens whenever Feature Planning submits, assigned to `tech_lead`, independent of which sign-off is live | agent_monitoring/plan_submissions.py:440-475 |
| Intake questions | Opened by the open-dossier job at stage `intake`, before level-1 is decided, to any persona the brief names | agent_core/cli/dossier.py:440-462 |
| Any question | `_open_planning_question_gates` validates `(stage, persona, kind)` and creates the row at once; it reads no sequence state | agent_monitoring/plan_submissions.py:96-213 |
| §03 card | `findGateApproval` maps §03 → `feature_spec`, a type no longer opened since R19 — the §03 card never finds its signer; `feature_spec_build` has no Dossier.tsx lookup | agent_monitoring/frontend/src/pages/Dossier.tsx:284-294 |
| Dossier page steps | The SPA keeps its own `SECTIONS` list, `featureStages` and `yourTurn` | Dossier.tsx:163, :2152, :2179 |

## KNOWN

- ADR 0212 §1 is already a binding per-gate table: gate → owner → artifact on the card → producer → plain layer, for every gate type incl. `feature_spec_build`, `pr_review`, `feature_build_pr`, `ui_review`, `policy_guardrail`, §11/§12 flips, `planning_question` — docs/decisions/0212-…md §1. It has no input-artifact column and no sequence position column.
- Six packet types exist, frozen by ADR 0099 §3: `feature_intent`, `feature_spec`, `ux_intent`, `test_plan`, `repo_handoff`, `deployment_view` — agent_monitoring/packet_types.py:71-137. The module lives in `agent_monitoring/`, not `agent_core/`. `verify_packet_wiring` checks producer/consumer call sites — :160-171.
- Everything else a gate shows is not a packet: the dispatch, the brief, section text, build evidence, review report, merge-gate ledger, candidate rule, profile answers (ADR 0212 §1 "Artifact" column).
- §11 and §12 ratify by a status flip with no approvals row; signature recorded in a sibling map since phase-b/73 (contract C5) — _helpers.py:1384-1386; requests/03 contract C5.
- Auto coverage exists only for `business_stakeholder` and `qa_test_owner`, because §11/§12 have no row to hang it on — _helpers.py:1339-1344.
- ADR 0185 §2 says the build chain is fixed after the human sign-offs; the default order puts `qa_test_owner` (`test_coverage`) last among sign-offs — _helpers.py:1430. `test_coverage`'s artifact is build evidence + the QE test plan (ADR 0212 §1), produced by the build — so tests cannot be meaningfully signed before the build.
- An artifact-less gate refuses Approve with 409 (ADR 0212 §3, built in phase-b/73).
- ADR 0185 §3: a not-yet-live gate has no row (absence, not filtering). §5: "A `planning_question` round (D16) is part of the live step's own decision — the sequence simply keeps waiting there."
- ADR 0204 §1: "'Upstream or downstream' is not a separate concept: any stage asks whichever persona owns the answer. That persona may already have signed an earlier gate, or may not have been reached yet."
- ADR 0204 §4: each question carries `blocking: true|false`; missing reads as blocking.
- ADR 0211 §4–5: questions render on the request page only, in the viewer's "Waiting on you" section.
- ADR 0198 §3: auto coverage never answers a question.
- Grandfathering precedent: ADR 0185 §7 — no stored sequence → legacy behaviour, no data migration.

## UNKNOWN

- Live prod state of dossier 422e003c: quoted in the owner's prompt (a `qa_test_owner` and a `security_compliance` question pending across two planning runs); not re-queried this session.

## CONFLICTING

- ADR 0185 §2 (build chain fixed *after* the sign-offs) · vs · plan_submissions.py:467 (`feature_spec_build` opens as soon as planning submits, while sign-offs are still running) and ADR 0212 §1 (`test_coverage` needs build output, yet sits inside the sign-off order).
- ADR 0204 §1 (upstream/downstream is not a separate concept) · vs · statement #2 (it is the concept).
- ADR 0151 §1 (the PM's level-1 approval ratifies §03) · vs · ADR 0212 §1 (§03's artifact is the `feature_spec` packet, which does not exist until Feature Planning runs after level-1).

## NEED MORE EVIDENCE

- (none yet)
