# 0177. The level-1 gate ratifies the repo set; the no-match fallback stays over-inclusive and labelled; sibling level-2 runs share one dossier-scoped answer set; and a dropped hand-off is withdrawn, never deleted

**Status:** Accepted
**Date:** 2026-09-20
**Unit:** gap **G8** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Scopes:** spec [phase-b/50](../constitution/specs/phase-b/50-the-level-1-gate-ratifies-the-repo-set/spec-plan.md)
**Builds on:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§1–§2 (the two-level decision, the over-inclusive dispatch, the human at level 1 — **the structure is
closed and untouched**), [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3/§6 (the ratified-set-at-the-gate pattern this decision extends to repos; a re-decision supersedes,
never edits), [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§5 (one level-2 job per newly-cut hand-off, VD10; per-connection admission), [ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
(a question is a routed approval, the answer rides on approve, rounds uncapped — **preserved, not
amended**), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1–§2 (one owning persona per gate), [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§1 (`withdrawn` is a packet status), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§1 ("the brain never knows another repo's file paths" — why option (b) in §3 dies), [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)
(deterministic joins stay LLM-free).
**Does not re-open:** the two-level decision + per-repo hand-off structure (ADR 0094 §1–§3); one
level-2 job per newly-cut hand-off, hand-offs cut once (ADR 0103 §5 VD10); the LLM-free level-1
join; questions as routed approvals with answers on approve (ADR 0108); only the owning persona or
org admin acts (ADR 0151 §1); mark-ready queues nothing (ADR 0152 §4).

## Context

Level-1 approval cuts one signed `repo_handoff` packet per repo the dispatch names and enqueues one
level-2 planning job per newly-cut hand-off
(`agent_monitoring/api/_helpers.py::_approve_level_1_decision:3800`; the cut-once rule and the
per-hand-off enqueue are verified in its body). Two structural problems survive that design, verified
against the code on **2026-09-20** — every anchor in this ADR was re-checked by the deciding session:

- **The dispatch is a keyword match, and its fallback is the whole roster.**
  `compute_level_1_dispatch` (`agent_monitoring/level_1.py:97–157`) matches the request text against
  stored blocks by tokens; when nothing matches it returns **every** realized repo with a `note`
  saying so, and `over_inclusive: True` is a constant, not a confidence. Over-inclusive is the stated
  design (ADR 0094 §1: *"over-returning is the right failure for a dispatch layer"*); the problem is
  that "everything, by default, from one keyword pass" reaches the approver as an ordinary dispatch —
  the note exists in the payload but is folded into a generic "about scope" string on the card
  (`agent_monitoring/frontend/src/pages/Dossier.tsx:669`), so a full-roster fallback reads the same
  as a precise match.
- **The approver cannot correct the repo set.** Personas are editable at level-1 approval
  (`ratified_personas`, ADR 0100 §3 — the card already renders persona checkboxes,
  `Dossier.tsx:769`), but `dispatch.repos` is consumed as-is: the approve form has no repo
  checkboxes and `_approve_level_1_decision` loops `dispatch.get("repos", [])` verbatim. A wrong set
  is only fixable by re-opening level-1 — and until this decision, nothing defined what that does to
  an already-cut hand-off or an in-flight level-2 job.
- **Sibling level-2 runs plan from inconsistent answers.** Each repo's level-2 run plans
  independently (`cmd_level_2` → `submit_plan`, the one writer). A `needs_clarification` run opens
  one `planning_question` approval per target persona
  (`agent_monitoring/plan_submissions.py::_open_planning_question_gates:53–111`), answering resolves
  it (`_helpers.py::_approve_planning_question:4153`), and when the **run's** last pending question
  resolves, planning replays (`_maybe_resume_planning:4198`) — scoped to one `run_id`. Two repos
  planning one feature can ask the **same** question twice; answering one does not reach the other,
  and nothing stops the repos planning from different answers. The round counter already spans the
  dossier across runs (`find_planning_question_approvals` is keyed on `dossier_id`) — the coordination
  gap is in the questions and answers, not the rounds.

Gap **G8** collects these three. They are one session because they are one surface: what the level-1
approver sees and can correct, and what the level-2 runs it launches share.

## Decision

### 1. The repo set is ratified at level-1, exactly like the persona set

The approve form gains **repo checkboxes, seeded from `dispatch.repos`** — the exact
`ratified_personas` pattern (ADR 0100 §3): the computation proposes over-inclusively, the named human
trims or restores, the gate's approve payload carries the ratified set, and hand-offs are cut **only
for the ratified set** (`_approve_level_1_decision` loops the ratified repos, not the computed
dispatch). The dispatch stays LLM-free and unchanged; the edit is a human act on its output.

Three sub-calls, recorded so they are not re-litigated:

- **An empty ratified repo set is legal** — mirrors ADR 0100 §3's empty persona set. Zero hand-offs,
  zero level-2 jobs, zero persona gates from the edit, and the dossier still reaches close through
  the go/no-go. Nothing dispatches; that is a decision, not a failure.
- **`predicted` touches are written from the ratified set, not the computed dispatch.** The ADR 0094
  §5 benchmark compares what was *decided* against what was *done*; a touch row for a repo the
  approver struck would measure the computation. The computed original stays on the approval row's
  `patch_data` for attribution.
- **The cut-once check ignores withdrawn packets.** Today it skips a repo that already has *any*
  `repo_handoff`; a repo whose hand-off was withdrawn by §4 and later re-added on a superseding
  level-1 must get a **fresh** hand-off and job, not a silent skip against a dead packet.

A repo set edit follows the same accountability rule as every gate: only the owning persona (the
Product Manager, ADR 0151 §1) or the org admin acts, and the requester is barred exactly as before.

### 2. The no-match fallback stays, and the card must say so

When the keyword pass matches no block, the dispatch still returns the full roster — option (b)
(fall back to nothing, make the approver pick) silently plans nowhere and contradicts ADR 0094 §1's
over-inclusive rule; option (c) (an LLM matching pass) re-opens the closed LLM-free join. What
changes is the surface: **"matched nothing — every repo proposed" is rendered as its own prominent
state on the approval card**, next to the repo checkboxes of §1, so the edit is informed. The
matched case keeps its ordinary presentation. The join itself gains no input, no model call and no
confidence number — `over_inclusive: True` stays a constant property of the output, exactly as
`level_1.py`'s comment states.

### 3. Clarifying questions coordinate through a dossier-scoped registry; per-repo isolation is preserved

A newly opened `planning_question` on a dossier is checked against the **open** `planning_question`
approvals already pending on the same dossier. A match — **normalized question text, equal,
LLM-free** (whitespace/case/punctuation-insensitive; a non-match just asks again, which is today's
behaviour and costs nothing) — **links** the new approval to the open one. Answering a linked
question **auto-resolves its open duplicates with the same answer and the same resolver**; the answer
still rides on `approve` with the unchanged 422-on-empty (ADR 0108 §3), the sibling's resolution
records where the answer came from, and rounds stay uncapped and surfaced (ADR 0108 §6). Every
later planning replay on the dossier is **pre-seeded with all prior dossier answers** — the
`--clarifying-answers` file a replay already carries gains the dossier's earlier rounds, so two repos
can no longer plan one feature from different answers even when no question text ever matched.

**Why not one shared run for the feature (option b):** a level-2 run is admitted per connection —
`agent-cli level-2 --handoff-packet-id <id> --repo-connection-id <id>` admits the hand-off *keyed on
that repo* (ADR 0103 §5) and produces that repo's own `feature_spec`. One shared run needs a
multi-connection run shape and a hand-off that is not per-repo — it re-opens the per-repo hand-off
structure, and it puts one run's planner in possession of every repo's slice, which is the merged
picture ADR 0094 §1 refuses ("the brain never knows another repo's file paths"). The registry keeps
each repo's planning isolated and coordinates only the *answers*, which is exactly what "every
cross-repo question and answer goes through the brain" describes.

**ADR 0108's shape is preserved edge to edge:** a question is a routed approval, one per target
persona, assigned down the existing fallback chain; the answer rides on approve; approving without
answers is a 422; rounds are uncapped; `recycle` stays refused. Nothing here gives the orchestrator
a pause, a cursor, or a mid-run channel (ADR 0108 §5).

### 4. A dropped hand-off is withdrawn, its queued job cancelled, its in-flight job refused — no new state

When a repo leaves the ratified set — by a §1 edit or a superseding level-1 re-decision (ADR 0100
§6's shape) — what happens to what was already cut is decided explicitly from machinery that already
exists (no new status, no new table, no migration):

- **The cut `repo_handoff` packet is withdrawn, not deleted and not superseded** —
  `db.withdraw_packet` (`db_sqlite.py:4243`) sets `status='withdrawn'`, a status ADR 0099 §1 defined
  for exactly this. This mirrors `_withdraw_dropped_persona_gates`
  (`_helpers.py:3773`): dropped personas' still-open gates are *withdrawn, not deleted, and say why* —
  the packet gets the same treatment, with the withdrawal reason naming the level-1 decision that
  dropped it. A superseding packet would lie (no replacement exists — the repo is *out*).
- **Its queued (not yet claimed) level-2 job is cancelled** — `db.cancel_job`
  (`db_sqlite.py:1221`), the existing lifecycle verb; a cancelled job is visible, not lost.
- **An in-flight level-2 job fails admission fail-closed** — `require_admitted_packet` admits only
  `signed` packets (`agent_core/packet_admission.py:162`); a withdrawn packet is not signed, so the
  run exits non-zero with the named refusal. No plan is written; the failure is visible in the run
  record. This is ADR 0101 §2's rule doing its job, not a new mechanism.
- **Resolved things stay resolved** — a repo that already finished planning keeps its plan and its
  history; a withdrawal reaches nothing that already happened. And per ADR 0103 §5 VD10's cut-once
  rule, re-approving a level-1 gate still never regenerates a live hand-off — only §1's
  withdrawn-packet fix lets a genuinely re-added repo start again.

## Rejected alternatives

- **The dispatch is final; a wrong set is fixed by re-opening level-1 (option b).** Rejected: the
  gate already edits one over-inclusive agent proposal (personas, ADR 0100 §3); repos are the same
  shape, and refusing the edit makes the cheapest correction a full second gate cycle — while the
  paid level-2 jobs for the wrong repos are already running.
- **Fall back to nothing and make the approver pick (§2 option b).** Rejected: it converts a
  keyword-pass miss into zero proposed repos, silently plans nowhere, and contradicts ADR 0094 §1's
  own wording — over-returning is the right failure for a dispatch layer.
- **A cheap LLM matching pass for blocks (§2 option c) or for question dedup (§3).** Rejected: the
  level-1 join is LLM-free by closed decision, and both matches are joins the session constraint
  keeps deterministic. A conservative text match that misses costs a duplicate question — the
  status quo; a model that mislinks costs a wrong answer planted in two repos' plans.
- **Route all questions for a feature through one shared run (§3 option b).** Rejected — §3: it
  collapses per-repo isolation (ADR 0094 §1, ADR 0103 §5) and re-opens the per-repo hand-off
  structure.
- **Leave it; humans answer twice (§3 option c).** Rejected: it is the status quo failure — same
  question answered twice on one feature, and sibling repos free to plan from inconsistent answers.
- **Auto-resolve the linked duplicate only after its own approver re-approves.** Rejected: it is
  option (c) wearing gloves — the human still answers twice, and the second answer can disagree with
  the first, which is the inconsistency §3 exists to remove.
- **Delete a dropped repo's hand-off packet.** Rejected: provenance is first-class (ADR 0099 §4);
  a deleted packet erases the record that this repo was once dispatched. Withdrawn keeps the row and
  the reason.
- **Mark the packet `superseded` on drop.** Rejected: superseded means *a replacement exists*
  (`supersede_packet` creates one; ADR 0102 §2's recycle marks it before regeneration). A dropped
  repo has no replacement — `withdrawn` is the honest status.
- **Write `predicted` touches from the computed dispatch even when the approver edits the set.**
  Rejected — §1: the benchmark measures the decided plan; the computed dispatch stays on the
  approval row for attribution.
- **Treat an empty ratified repo set as a 422.** Rejected — §1: it is the dependency-bump path's
  twin, and forcing a repo re-opens the over-inclusive failure §2 just closed from the other side.

## Consequences

- **The level-1 approve payload gains an optional ratified repo set** (absent = the computed
  dispatch stands, exactly like absent `ratified_personas`), and `_approve_level_1_decision` loops
  the ratified set for both the touch rows and the hand-off cut. The SPA card gains repo checkboxes
  seeded from `dispatch.repos` and the prominent no-match state of §2.
- **A withdrawn packet's withdrawal reason names the decision that dropped it**, and the cut-once
  check narrows to live (non-withdrawn) hand-offs — a re-added repo re-dispatches.
- **A `planning_question` approval may carry a `duplicates_approval_id` link**, and resolving a
  linked question resolves its open duplicates with the same answer, attribution preserved. The
  replay's `--clarifying-answers` file gains the dossier's prior rounds.
- **No migration** — packets, approvals, jobs and `patch_data` already carry everything; `withdrawn`
  and `cancelled` are defined statuses; the link lives in `patch_data`.
- **Cost falls where the problems were paid:** an odd-wording request no longer buys a full-roster
  LLM planning fan-out unchecked (the approver sees the fallback state and trims), and a
  two-repo feature no longer pays for the same answer twice.
- **The docs reconcile set moves with the build** (workflow 02 rows 4/7, the map's level-1 and
  planning rows, `approval-model.md`'s withdrawn-status note) — this ADR decides; those rows
  describe today's code until the code changes, per spec phase-b/50's task files.
