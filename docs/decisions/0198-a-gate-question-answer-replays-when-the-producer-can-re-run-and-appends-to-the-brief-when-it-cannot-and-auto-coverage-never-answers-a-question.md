# 0198. A gate question's answer replays when the producer can re-run, appends to the Feature Brief when it cannot, and auto coverage never answers a question

**Status:** Accepted
**Date:** 2026-09-23
**Unit:** **U16** ([unit-catalog.md](../roadmap/unit-catalog.md) § U16) · stream `agent-context`
**Scopes:** spec [phase-b/66](../constitution/specs/phase-b/66-the-gate-question-generalised/spec-plan.md)
**Builds on:** [ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
§3 (the answer re-invokes planning as a new job), [ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
(the Feature Brief's append contract — the same mechanism, never a parallel ledger),
[ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
§3/§4 (auto coverage), [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§3 (sibling runs share one answer set), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
§1 / [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (the R19 replay-refusal
rule), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced), [ADR 0066](0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)
(one authored source per fact).

## Context

Today an answer has exactly one downstream: the last pending `planning_question` on a run
resolves, `_maybe_resume_planning` drains the run's answered questions into one
`--clarifying-answers` file, and planning is re-enqueued from the argv stashed at open
(`_helpers.py:4962–5056`). That contract is married to a producer that *has* a re-run path. The
owner's requirement generalises questions to any gate's producing agent — and some of those
producers will have no re-run path to enqueue. The contract has to say, for every producer,
what "answers ready" does.

## Decision

### 1. The replay contract is general: stash on open, drain on last-resolve, refuse a non-replayable stash — unchanged, because it never names planning

The mechanism keys on the type constant, not on planning: a producer **with** a re-run path
stashes its replay action and argv on the question payload at open (the existing
`planning_replay_action` / `planning_replay_argv` keys — [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§1 keeps the names); when the **last** pending question on the run resolves, the run's answered
questions drain into one file and the replay is enqueued — exactly `_maybe_resume_planning`,
which generalises to every stage without edits because it reads no stage name. Two rules
carry over verbatim and are now the general contract:

- **The R19 refusal:** a stashed argv naming only a local `--repo-path` cannot be replayed on
  our servers — the refusal is recorded on the approval's reason field and nothing is enqueued
  (never a run against our own image, [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md);
  `_helpers.py:4996–5006`, [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
  §1). A stash with no replay action at all is a different case — §2.
- **Sibling runs share one answer set** ([ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
  §3): every replay carries the dossier's prior answers, resolved `resolved_via` duplicates
  contributing nothing of their own. The linking identity is now stage-wide
  ([ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
  §4); the sharing rule does not change.

### 2. A producer with no re-run path: the answer becomes context, and the gate resolves

A producing stage that has no re-run path stashes **nothing**. When its question resolves:

- **No job is enqueued.** The run is not re-invoked; there is nothing to re-invoke it *as* —
  and the orchestrator still learns no new trick ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  §5 stands: no pause, no cursor, no "what runs next" resolver).
- **The answer reaches the producer the only way it can: as context.** The resolution appends
  the question and its answer to the dossier's **Feature Brief** — through the *same* append
  mechanism Session 1 built ([ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
  §1's deterministic resolve-time record; `db.append_dossier_feature_brief`), never a parallel
  ledger. Two ledgers of the same facts is the drift failure
  [ADR 0066](0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md) exists to
  prevent. The entry is composed from the resolution's own strings — stage, persona, round,
  question, answer, the verb that resolved it, `resolved_by` — no model call, no paraphrase
  (the answer is already the human's words). Best-effort like every append: a failed write
  never fails the resolution ([ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
  §3).
- **A producer *with* a re-run path appends the same record at resolution too** — the brief's
  round entry (which `submit_plan` already writes when the replayed plan lands,
  [ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
  §1) records what the *plan* decided; the resolution append records what the *human answered*.
  Both are resolve-time deterministic records of the same resolution event, one store, one
  writer each.

The distinction is stashed-at-open, checked at resolve: `replay_action` present → drain and
re-enqueue when the last question resolves; absent → append and resolve, nothing enqueued.
Today's `ValueError` for a stash-less row is *wrong for the general case* — it treated "no
stash" as corruption because the only producer always stashed; under this decision a missing
stash is a legitimate shape, and the guard narrows to the actual corruption case (a stash
naming a local `--repo-path`, §1).

### 3. Auto coverage never answers a question

A persona with a pending `gate_question` on the dossier is **not auto-resolvable** while it is
pending: the `auto-persona-decision` job (`cmd_auto_persona_decision`) refuses — the gate stays
pending for a human, the refusal is visible (the job records the skip; nothing resolves), and
the run's other machinery is untouched. The rule is checked at resolution time, not only at
enqueue, because a question can open *after* a covered gate is already pending.

The reason, stated so the cheap comparison stays unavailable: an auto decision is a model
ratifying an artifact under a standing admin delegation ([ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
§3). A question is the producing agent saying it *cannot finish* — a model answering it on the
human's behalf is a materially different act, which is exactly why ADR 0053 §3 never reached
this gate. The owner confirmed the rule's shape at this session's opening; this ADR records it
as an amendment to ADR 0053's reach, not a silent extension.

### 4. The other verbs generalise unchanged

`approve` (requires answers — the 422), `approve_with_conditions`, `reject` (the reason becomes
the answer of record), `hold`, `kill` (abandons the run, nothing enqueued), and **`recycle` is
refused (422)** — re-running with no new input just re-asks ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
§9). None of these names a producer; all of them apply to every stage with no edit.

## Rejected alternatives

- **Re-enqueue the producing job even without a stash** (re-run from the dossier's current
  state). Rejected: reconstructing an invocation is guessing — the same refusal
  `_regenerate_recycled_packet` already makes — and a job re-run that bypasses the producer's
  own stash is a second "what runs next" resolver
  ([ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §8's rejected layer, arriving as a fallback).
- **Marking the answer "delivered" and leaving the producer's gate to pick it up on its next
  run** instead of appending to the brief. Rejected: nothing would read it — a resolve path
  that polls the brief is a resolve-path read of the brief, which
  [ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
  §3 forbids outright; the append is a record, not a mailbox.
- **Extending auto coverage to answer questions under the standing delegation.** Rejected — §3:
  a model answering for a human the exact act the gate exists to elicit is the delegation's
  purpose inverted.
- **Blocking the auto job at enqueue time only** (refusing to enqueue while a question is
  pending). Rejected as *insufficient*: the question can open after the enqueue, so the check
  must sit where the decision happens — at resolution — for the guarantee to hold. (The enqueue
  site may also skip, as an optimization; the resolve-time check is the binding one.)
- **A dedicated "answers" side-channel** (a route or table answers land in before resolve).
  Rejected: ADR 0108's rejected alternative — two round-trips and a third state — now with a
  second store to drift.

## Consequences

- **`_maybe_resume_planning` narrows its stash guard** (local-`--repo-path` refusal stays;
  no-stash becomes the legitimate no-replay shape) and its drain check keys on the type
  constant only — already stage-agnostic.
- **Every `gate_question` resolution site gains one best-effort brief append** (the same helper
  the U15 resolve-time appends use), composed from the resolution's own strings.
- **`cmd_auto_persona_decision` gains the pending-question refusal**, visible on the job output
  and the gate row; ADR 0053's reach is amended by name.
- **The Feature Brief's composed log shows the negotiation at every stage** once producers
  beyond planning exist — no new read surface; the composition helper already reads resolved
  approvals ([ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
  §1) and this adds no second copy of any fact.
