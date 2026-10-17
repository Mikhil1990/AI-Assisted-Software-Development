# 0201. A failed QE derivation fails open with a visible marker, and auto coverage never approves a model-drafted test plan

**Status:** Accepted — decided 2026-09-23 (Mode A, unit **U17**, stream `agent-context`). Spec
[phase-b/67](../constitution/specs/phase-b/67-the-qe-agent-drafts-the-test-plan/spec-plan.md)
(decisions closed 2026-09-23; ready to schedule).
**Date:** 2026-09-23
**Builds on:** [ADR 0200](0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)
(the QE agent and its call site), [ADR 0183](0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
§3 (the fail-open surfacing shape: a failure is recorded, rendered and swallows nothing),
[ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§4 VD9 (only a human signature admits a `test_plan` — the downstream fail-closed that makes
fail-open safe here), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surface, never enforce), [ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
§3–§4 (covered auto — amended by name, the ADR 0198 precedent),
[ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
§3 (auto coverage never answers a question — the same amendment pattern this decision extends),
[ADR 0188](0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
§3 (the owed-evidence acknowledgment pattern — considered, not taken).
**Scopes:** unit **U17**.

## Context

The regex that drafted `test_plan` packets until
[ADR 0200](0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)
replaces it could never fail: a pattern match over the diff always "succeeds", even if only to emit
one filler case ("tests included in the implementation diff"). A model call is different — it can
raise (no credentials, provider error) or return an empty reply ([ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
§4's truncated-reply reality). The owner decided the failure contract this session, explicitly:
**fail open with a visible marker — leave a note, move on.** And, separately, that a model-drafted
artifact is a different thing from a regex-derived one for auto coverage: **the human always signs.**

## Decision

### 1. Fail open: no packet, a named marker, rendered — never a regex fallback

A failed QE derivation (exception or empty/shape-invalid reply) leaves exactly:

- **No `test_plan` packet.** Nothing is drafted, nothing unsigned is stored, nothing pretends to
  have been reasoned about.
- **A `test_plan_error` marker** on the build result — mirroring `FeatureBuildResult.self_check_error`
  (map/03 R4 row 7), the established way `cmd_build` surfaces a non-fatal pass failure — recorded in
  the run context, printed by `agent-cli build` ("Test plan NOT drafted: …" alongside the existing
  "Self-check …" line), carried in the PR body where `self_check_error` goes, and rendered on the
  `test_coverage` gate card so the human who eventually looks at that gate sees why no draft waits
  for them. The shape is ADR 0183 §3's: recorded, rendered, swallows nothing — best-effort
  display, never a reason to block a gate by itself.

This is the ADR 0183 pattern, not the ADR 0188 §3 pattern — the owner chose it deliberately. The
distinction matters and is safe **because ADR 0103 §4 VD9 already fails closed downstream**: the QA
merge gate refuses to open `feature_build_pr` without a *signed* `test_plan`. No draft exists ⇒
nothing to sign ⇒ no merge gate. The feature cannot merge untested because a drafting call
failed — the admission boundary is the backstop, and it is unconditional. What fail-open buys is
that a transient model failure does not manufacture a new blocking state or a new owed-evidence
ritual on top of the one VD9 already provides.

The human paths out of a failed draft are the two that already exist, needing no new machinery:

1. **Re-run the build** — the retry re-runs the QE draft (and the skip-if-exists guard is moot,
   because no packet exists).
2. **Author the `test_plan` by hand** — through the existing generic human packet write path
   (`producer='customer'`-shaped `create_packet`, the same door `ux_intent`'s human-authored
   packets use), then sign it. The gate's owner may always write their own plan.

**The regex is deleted, and a silent regex fallback is the named wrong answer.** Keeping
`_derive_test_cases_from_patch` behind a "model unavailable" branch would launder unreasoned output
back in behind an agent label — the exact defect this unit exists to remove, now wearing a better
disguise. No task file may offer it as a branch; a build that falls back to the regex has violated
this ADR, not recovered from an error.

### 2. Auto coverage never approves a model-drafted test plan — ADR 0053 amended by name

The `qa_test_owner` is a covered-auto persona (ADR 0053 §3: `COVERED_AUTO_PERSONAS`). That was
tolerable — or at least arguable — when the artifact under sign-off was regex-derived: the auto
recommendation and the artifact had the same (non-)reasoning provenance. Once the draft is the
product of a reasoning QE agent, auto-approving it is **the machine-agrees-with-machine pattern the
HITL model exists to prevent**: one model drafts the plan, another model ratifies it, and no human
anywhere thought about the tests.

**Decision: when the dossier's draft `test_plan` was produced by the QE agent (`producer="agent"`,
`produced_by="qe"` — which is every draft from this unit on), `cmd_auto_persona_decision` refuses
the `test_coverage` gate at resolution time, visibly** — the same fail-closed shape ADR 0198 §3
added for pending gate questions: a printed skip with its reason, the gate left `pending` for a
human, the job exiting without resolving. The check sits beside the pending-question check in
`agent_core/cli/dossier.py::cmd_auto_persona_decision`, is evaluated at resolution time (not only
enqueue), and keys on the packet's producer identity — not on a per-dossier flag.

The effect on the covered-auto table is stated plainly: **`test_coverage` stops being
auto-resolvable in practice.** `qa_test_owner` stays in `COVERED_AUTO_PERSONAS` (removing it is a
schema-adjacent change with migration-shaped fallout this unit does not want), but the gate it owns
now always ends at a human: either the QE agent drafted a plan and a human must sign it, or no plan
exists and the auto verdict fails closed on the absence (the pre-existing
`_test_coverage_build_evidence` behaviour). An admin who enables auto for this persona sees the
refusal in the job output, not a silent no-op.

## Rejected alternatives

- **Fail-closed block (ADR 0188 §3's owed-evidence pattern)** — rejected by the owner this session:
  it stacks a second blocking ritual on a gate whose admission boundary already fails closed, and
  treats a transient drafting failure like a human's declared absence.
- **Silent regex fallback** — the named wrong answer, §1 above.
- **Fail-open with no marker** — a failure nothing records is indistinguishable from a build that
  never ran the pass; ADR 0183 §3's shape exists precisely so fail-open never means silent.
- **Keying the auto refusal on a new per-dossier admin flag** — a configuration surface for a
  boundary the HITL model already settles; the producer identity is the fact, and it is already
  stored on the packet.

## Consequences

- `cmd_build` gains one failure branch (marker + no packet) and loses the regex's always-succeeds
  behaviour; the merge gate's VD9 refusal is the unchanged backstop.
- `cmd_auto_persona_decision` gains one refusal beside ADR 0198 §3's — same shape, same resolution
  time, same fail-closed posture; ADR 0053 §3's reach for `test_coverage` is narrowed by name, the
  second such amendment (ADR 0198 was the first).
- The `test_coverage` gate card renders the marker when a draft failed, the packet when one waits,
  and the build evidence either way (ADR 0113 §4 — rendering never changes what is signed).
- The map's reconcile set moves with the build: `map/03`'s R4 rows 7a/7b, `map/01`'s agent row, and
  `map/05`'s card-surface rows are edited by the build session, not by this one.
