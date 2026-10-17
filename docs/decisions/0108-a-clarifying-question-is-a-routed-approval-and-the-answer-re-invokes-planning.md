# 0108. A clarifying question is a routed approval carrying the agent's questions; the answer re-invokes planning as a new job, and the orchestrator does not learn to pause

**Status:** Accepted **Changed 2026-10-18 (owner review):** The question mechanism was re-decided by [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)–[ADR 0206](0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) (one question channel); this ADR survives only for re-invoking planning on an answer.
**Date:** 2026-09-08
**Builds on:** [ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
(persona-gated ratification, dossier-scoped), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced), [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
(every persona gate is conditional on the ratified set), [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§1/§2 (the six decision verbs; a reviewer's text threaded into a producing agent's own input and
re-run), [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§2 (`--dossier-id` is optional; a run may have no dossier), [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§8 (there is no workflow-definition layer, and the orchestrator stays a queue of `agent-cli`
invocations).
**Preserves:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7's cap of **two** mandatory human touchpoints — this gate fires only when the agent actually asks
(§4 below).
**Scopes:** unit **D16**; spec [phase-d/25](../constitution/specs/phase-d/25-the-clarifying-question-is-a-routed-gate/spec-plan.md).

## Context

[hitl-decision-model.md](../product/hitl-decision-model.md) rows **2** and **3** have been ⬜ since
the table was written: *during Feature Planning, answer a clarifying question about product intent*
(Product Manager) and *about a business rule or edge case* (Domain Expert). Neither has a screen, a
routing rule, or a mechanism.

They are structurally unlike every other row in that table. Rows 1, 4, 5, 6, 7, 8, 9 and 11 all
**ratify an artifact an agent already finished producing** — a scope, a spec, a test plan, a patch, a
PR, a change proposal. A clarifying question is the opposite: the agent stops because it cannot
finish, and needs an answer before it can continue. The obvious reading is that this requires the
orchestrator to pause mid-run, and the obvious reading is wrong.

**Four things already exist, verified in the source on 2026-09-08, and together they are the whole
mechanism:**

- **The questions themselves.** `FeaturePlanningAgent._parse` already returns
  `FeaturePlanResult(status="needs_clarification", questions=[…])`
  (`agent_core/agents/feature_planning.py:98`), and its prompt already instructs *"progressive
  clarification… ask at most 2-3 targeted questions"*.
- **The stop.** `cmd_plan` prints them and finishes the run as `pending_clarification`
  (`agent_core/cli/plan_build.py:339`). The run ends cleanly; nothing hangs.
- **The re-entry.** `agent-cli plan --clarifying-answers <file>` already reads a file into
  `context.metadata["clarifying_answers"]`, which the prompt already renders under its own heading
  (`agent_core/cli/plan_build.py:241`, `agent_core/agents/feature_planning.py:67`).
- **The resume-on-approval pattern, twice over.** `_approve_feature_spec_build_approval` resolves a
  gate and enqueues the next job with its argv; and [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §2's `recycle` threads a reviewer's free text verbatim into a producing agent's stashed input and
  re-runs it (`_regenerate_recycled_packet`, `agent_monitoring/api/_helpers.py:3153`).

What is missing is not a pause. It is that the questions reach **nobody**: they go to a worker's
stdout, the run ends `pending_clarification`, and no human is told, routed to, or able to answer.

`docs/product/approval-model.md` already reserves the gate type — `planning_question`, *"Product
Manager / Domain Expert · question text + context excerpt · Feeds the answer back into planning · ⬜"*
— and already records the true blocker: *"would still need a payload column + screen: the agent-side
data already exists in `ContextBus`."*

## Decision

### 1. The questions become one `planning_question` approval **per target persona**

Feature Planning tags each question it asks with the persona it is for. `cmd_plan` opens one
`planning_question` approval per persona present, each carrying only that persona's questions in
`patch_data`, assigned through `dossiers.claims_json` exactly as every other dossier gate is.

One approval per persona, not one per question and not one for all of them:

- **Not one for all of them**, because `approvals.persona` and `assigned_to` would then be a lie for
  half the content, and [personas.md](../product/personas.md)'s founding rule is that *no decision
  routes to a generic "human" or "approver"*. A Domain Expert's edge-case question sitting in a
  Product Manager's queue is that rule broken in the one place it was written for.
- **Not one per question**, because a run asking four questions would open four gates, and the
  direction of travel in this system is fewer stops, not more rows.

**The agent tagging the routing does not reduce its own oversight**, and the distinction from
[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§1 (the work kind is human-set and never derived) is exact: the kind decides *whether and by whom*
work is reviewed, so a pass that set it could route around review. A question's target persona
decides only *who reads a question that is being asked either way*. Mis-routing is visible and
cheap — the wrong persona says so, and the question is still asked.

### 2. The gate is assigned down the chain that already exists — it is never unroutable

The assignee is, in order: the ratified persona's claim; failing that, an eligible `level_1_decision`
signer (`architect · product_manager · tech_lead`, [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§5); failing that, unassigned, which an org admin resolves as tier-1b substitute
([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5).

This is not new machinery. It is the same fallback `_maybe_open_closing_gate` already runs when
`business_stakeholder` is not in the ratified set. It exists because **a question with no possible
answerer is a stall, and a stall is worse than a mis-route**: under
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §5 a
persona outside the ratified set owes nothing, so without this chain a feature whose ratified set
excludes both PM and Domain Expert would produce questions nobody could ever resolve.

### 3. The answer arrives on the approval, and approving it **re-invokes planning as a new job**

The resolve request gains an optional `answers` payload, stored on `patch_data.answers`.
`approve` on a `planning_question` **with no answers is a 422** — approving a question without
answering it is not a decision, it is a lost run.
[ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§1's `conditions` free-text on `approve_with_conditions` is the precedent that a verb may carry text.

When the **last** pending `planning_question` on a run resolves, the answers are written to the file
`--clarifying-answers` already reads and the planning job is re-enqueued from argv stashed on the
approval — the identical shape `_regenerate_recycled_packet` uses today. Waiting for the last one
mirrors `_maybe_open_closing_gate`'s existing "no persona gate is still pending" condition.

**This is a real pause with a real resume, at the job boundary rather than inside a process.** The
distinction matters and is the whole of §5.

### 4. This adds no third mandatory touchpoint

The gate opens **only when the agent actually asks a question**. A planning run that produces a spec
opens none. Under [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7 a gate that fires on a condition is explicitly not a mandatory stop; the two unconditional stops
remain the level-1 decision and the close-time drift check.

### 5. The orchestrator does not learn to pause a running subprocess

`JobWorkerPool._run_job` stays `subprocess.Popen(["agent-cli", <action>, *argv])` with no cursor, no
resumable state and no mid-run channel to a human.
[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§8 rejected the workflow-definition layer one week ago and named the orchestrator's shape as
something that stays; teaching it to suspend and resume a live process is the same expensive branch
arriving under a different name.

**What a mid-run pause would actually cost, stated so the cheap comparison is not available later:**
a suspended-job state in two database backends, a resume cursor, a process that survives a worker
restart or is re-driven from the top anyway, and a second place where "what runs next" is decided —
which is precisely the resolver ADR 0104 §8 refused. What it would buy over §3 is that the agent's
process object stays alive, which no human and no artifact can observe.

### 6. Rounds are surfaced and never bounded

An answered run may ask again. Each `planning_question` carries which round it is, and the SPA shows
it. **There is no cap and no auto-abandon.** A counter that starts governing behaviour is the
governor [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
rejected and [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§5 refused to let the callback metric become. A human who judges it is going nowhere has `kill`,
which [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§1 already built for exactly this.

### 7. Dossier-scoped, like every gate before it

The gate opens only for a run carrying `--dossier-id`. A headless or CI `agent-cli plan` keeps
printing its questions and exiting 0, byte-for-byte as today —
[ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§2 made `--dossier-id` optional deliberately so headless callers keep working, and
[ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)'s scoping —
*"any later spec that wants persona-gated ratification on a different flow needs its own decision"* —
governs unchanged. Making the general pipeline persona-gated stays a separate decision nobody has
made.

### 8. No new packet type

[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3's six types are frozen and `packet_types.py::verify_packet_wiring()` is untouched. A question is
not a document that outlives the decision about it; it *is* the decision, which
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§2 puts on the approval row by construction. The named candidate for a seventh type remains Incident
Learning → Code Correction and nothing else
([ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7).

### 9. `recycle` is refused on this gate type

The other five verbs work unchanged: `approve` (with answers), `approve_with_conditions`, `reject`
(the reason becomes the answer of record and planning re-runs with it), `hold`, `kill`.
**`recycle` returns 422**, following the precedent
[ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
already set for `repo_handoff` and `feature_intent`: re-running the producer with no new input just
re-asks the same question, which is a loop wearing the costume of an action.

## Rejected alternatives

- **Pause the running subprocess and resume it with the answer folded into live context.** Rejected —
  §5. It is a resumable-job state, a cursor and a "what runs next" resolver, bought to preserve a
  process object nobody observes, one week after ADR 0104 §8 rejected that layer by name.
- **Leave the questions as advisory annotation on the resulting artifact.** Rejected: it is what
  happens today (stdout, `pending_clarification`, nobody told) with a nicer render, and it never
  produces an answer that re-enters planning — so rows 2 and 3 would still be ⬜ in substance.
- **One approval carrying every question, assigned to the Product Manager.** Rejected — §1. It makes
  `approvals.persona` inaccurate and routes a Domain Expert's decision to a generic queue, which is
  the one thing [personas.md](../product/personas.md) opens by forbidding.
- **One approval per question.** Rejected — §1: four questions, four gates.
- **Reuse `approve_with_conditions`'s `conditions` array as the answers.** Rejected: it overloads a
  field whose documented meaning is *"nothing verifies a condition"* onto *"the input the agent
  re-runs on"*, and every later reader of `conditions` inherits the ambiguity for one avoided
  request field.
- **A separate `POST /api/approvals/{id}/answers` route, then approve.** Rejected: two round-trips
  and a partially-answered gate that becomes a third state somebody has to reason about, to buy
  answer-drafting nobody asked for.
- **A seventh packet type for the question thread.** Rejected — §8.
- **A hard cap on clarification rounds.** Rejected — §6.
- **Make the general (non-dossier) planning path persona-gated too.** Rejected — §7; it is ADR 0022's
  explicitly separate decision, and it would break every headless and CI caller ADR 0103 §2 protected.
- **Let Product Understanding, not Feature Planning, decide who each question is for.** Rejected: the
  agent that wrote the question knows what it is about, and adding a second pass to route it is a
  model call and a hand-off bought to avoid a tag the producing agent can emit for free.

## Consequences

- **A new approval type, `planning_question`**, on the existing `approvals` table — **no migration**,
  the established pattern (`section_ratification`, `cloud_change`, `pr_review`, `seam_change`,
  `drift_check`).
- **`FeaturePlanningAgent` gains a routing tag per question** and its prompt gains the persona
  vocabulary for it. It stays class A under [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md);
  no new agent key. Its `SHARED_RULES` block is authored once and rendered
  ([ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)),
  so any rule text this adds must go through `scripts/render_agent_rules.py`, never into a `SKILL.md`
  by hand.
- **`cmd_plan`'s `needs_clarification` branch stops being a dead end** for a dossier-bound run. Its
  headless behaviour is unchanged and that is a criterion, not an afterthought.
- **`approve` gains an optional payload for one gate type**, and a 422 when it is missing there.
  `docs/product/approval-model.md`'s reserved `planning_question` row moves from ⬜ to built, and its
  `payload`/`thread` gap closes for questions the way ADR 0099 closed it for documents.
- **`hitl-decision-model.md` rows 2 and 3 close**, and the 2026-08-27 update's statement that they
  *"have no equivalent in the dossier flow either"* stops being true and must be reconciled rather
  than left standing.
- **The reject path is defined**, per `approval-model.md`'s own rule 5: a rejected question's reason
  is the answer of record and planning re-runs with it, rather than the run silently dying.
- **Auto coverage (tier 3, [ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md))
  does not reach this gate.** ADR 0053 §3 names three gate types and this is not one; extending it
  needs an ADR that amends 0053. Recorded as a deferral, not an omission — and note that a model
  answering a clarifying question on a human's behalf is a materially different act from a model
  ratifying an artifact, which is why it is not a one-line addition.
