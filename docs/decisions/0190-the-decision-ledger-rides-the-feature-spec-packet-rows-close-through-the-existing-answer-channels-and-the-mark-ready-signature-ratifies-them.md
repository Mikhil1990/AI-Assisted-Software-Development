# 0190. The decision ledger rides the `feature_spec` packet; rows close through the existing answer channels and the mark-ready signature ratifies them

**Status:** Accepted
**Date:** 2026-09-22
**Unit:** **U13** ([unit-catalog.md](../roadmap/unit-catalog.md) § U13) · stream `agent-context`
**Scopes:** spec [phase-b/61](../constitution/specs/phase-b/61-the-decision-ledger/spec-plan.md)
**Builds on:** [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 (the six packet types are frozen; the payload is the extension point),
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3
(ratify at the existing gate — no new mandatory stop),
[ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) (the routed
question whose answer re-runs planning),
[ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§4 (mark-ready signs the plan and queues nothing),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 (one owning persona per step),
[ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§2 (a superseding packet, never an in-place edit),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surfaced,
never enforced — stands unamended),
[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1 (rendering never changes what is signed),
[ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
(the U12 ledger whose boundary this decision keeps),
[ADR 0024](0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)'s
one-authored-source discipline (ids in data, never prose).

## Context

The repo develops itself through Mode A → Mode B — decisions closed before code, task files with
measurable criteria, review notes naming what a naive reading would ship — but the product ships
only the pipeline: planning produces a `feature_spec` packet (`summary`, `spec_markdown`,
`acceptance_criteria`, optional `plain_summary` / `out_of_scope` / `alternatives_considered`,
composed at `agent_core/cli/plan_build.py:504`), the Tech Lead's mark-ready signs it
([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§4), and the build admits it ([ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)).
Nothing on the packet says *what must be settled before this is buildable* or *what was settled and
where it is recorded*.

U12 built the gate-learning ledger (`dossier_learnings`,
[ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md))
and drew this unit's boundary in advance, in its own Consequences: *"U13's `decisions_verified` rows
live on the `feature_spec` packet and record **methodology** (what was settled before build); this
ledger records **gate learnings** (what the humans and runs said while deciding). Different objects,
different tables — U13 must not write `dossier_learnings` rows, and this ledger must not grow
decision-row keys."* U12's spec §Out-of-scope repeats it. The question U13 had to answer was
therefore never *where does the ledger live* — that was pre-drawn — but *how a row closes, and
whether an open row stops a human from marking the plan ready.*

## Decision

### 1. The ledger is two optional keys on the `feature_spec` payload — no migration, no seventh type, no dossier-level object

`feature_spec`'s `optional_fields` (`agent_monitoring/packet_types.py`) widen by exactly two keys,
written by planning when it (re)drafts the packet, omitted (never `""`/`[]`) when there are no rows
— the same A7 pattern every other optional key uses:

- **`decisions_required`** — the open rows, each `{question, owner_persona, why_blocks}`: the
  question that must be settled before this spec is buildable, the persona whose answer closes it
  ([ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
  §1's one-owner rule, applied to a row), and why it blocks readiness.
- **`decisions_verified`** — the closed rows, each `{question, answer, closed_by_persona,
  origin_id}`: the answer of record, the persona whose answer it was, and a **structured
  reference** to the row the answer came from — a `planning_question` approval id or a
  `dossier_learnings` origin id — never an id embedded in prose
  ([ADR 0024](0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)).

The payload is JSON; there is **no migration**. The envelope, provenance, admission check and the
six-type freeze are untouched
([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 — U12's `dossier_learnings` array set this exact precedent nine days ago).

### 2. The lifecycle: rows close through the channels that already exist; the mark-ready signature ratifies the closed set

A `decisions_required` row is closed by the answer of the persona the row names, arriving through
one of the two channels that already carry a recorded human answer to planning:

- **A routed question** — planning submits the row as a `planning_question`
  ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)); the
  persona's answer re-runs planning, and the **superseding re-draft**
  ([ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §2) moves the row into `decisions_verified` with `origin_id` = that approval's id.
- **A recorded learning** — where a `dossier_learnings` entry (U12's ledger) already settles the
  question, planning's re-draft cites it: `origin_id` = the learning's origin reference.

Planning moves the row; planning never *authors* the answer. The `answer` text is the human's
recorded answer carried verbatim, attributed in data (`closed_by_persona`, `origin_id`) — a
re-draft that paraphrases an answer into its own words is the second-source-of-truth failure
[ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§Rejected already named once.

**The closed set is ratified by the `feature_spec_build` approval** — the Tech Lead's mark-ready
click, which already signs the packet
([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§4). Signing the plan signs the decision record it carries. This is
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3's
pattern — *ratify at the existing gate* — applied to the gate that actually ratifies a spec. The
level-1 gate cannot play that role here for the same reason ADR 0100's own ratification could not
sit at `feature_scope`: **level-1 resolves before the packet exists**, so there is no row set to
ratify yet. No new gate type, no new verb, no new route — guardrail K3 is not triggered.

### 3. An open row is surfaced at mark-ready, never blocking — ADR 0039 stands unamended

The mark-ready card renders the open `decisions_required` rows in front of the Sign control —
content, not a control
([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1: rendering never changes what is signed). The click is never disabled, refused or confirmation-
gated by a row. The honest case for blocking was weighed — *"don't let a human mark it ready while
the spec itself says it isn't"* — and rejected: "ready to build" is already a human act whose whole
meaning is the signature, the row's `owner_persona` already names the human whose answer is
outstanding, and a block on data the signer cannot edit (only a re-plan can close a row — §2)
converts a surfaced fact into a deadlock only the routing table can break. This is the unit's
Done-when default — *"surfaced, not blocked (ADR 0039 discipline) unless the owner decides
otherwise"* — and the owner confirmed 2026-09-22: **surface, never block.** No
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) amendment, no
second ADR, no stop-and-ask.

### 4. Build incorporation is named, not built: the packet is the input

The closed decision set reaches the build the same way the spec does — inside the signed
`feature_spec` payload the build already admits
([ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)).
No new pathway, no U12 dependency, no admission change: a signed packet carrying
`decisions_verified` admits exactly as one without it. What the build *does* with the verified set
once it has it (surfacing it to the developer's Claude Code, checking rows before work starts) is
a follow-up concern and is deliberately unspecified here — the record exists and travels; that is
v1's whole claim.

### 5. Named deferrals, with the condition that reopens each

- **Per-task decomposition (the `tasks/` concept with per-task evaluation criteria).** Deferred.
  Revisit when a signed org's build needs per-task criteria in-product, not just the spec packet's
  acceptance criteria.
- **Review notes ("known regressions that pass a naive reading").** Deferred. Revisit when an org
  loses work to a naive-reading regression — the marker
  [ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) calls a
  marker, not a brake.
- **A signer-side close affordance** (the Tech Lead settling a row at mark-ready without a
  re-plan). Deferred. Revisit when a signed org's signer is settling rows at ready-time in
  practice; until then the only close path is the re-draft (§2), and the signer's recourse for a
  spec whose open rows are unresolved is send-back (reject with a reason), which already exists.

## Rejected alternatives

- **A dossier-level decision object** (a table or column beside U12's `dossier_learnings`).
  Rejected: it is exactly the second overlapping object the unit exists to not create —
  [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
  pre-drew the boundary, and a per-request methodology record is read by exactly the surfaces that
  already read the packet (the signer, the build). A second accumulation object would need its own
  read paths for no reader that the packet does not already reach.
- **A seventh packet type** (`decision_ledger`). Rejected:
  [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3 froze the six types and
  [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
  §7 names the one legitimate seventh-type candidate (unit A2's, still unbuilt). The ledger is not
  a producer/consumer document exchange — it is part of the spec document.
- **A decisions row as its own small gate.** Rejected: new mandatory stops are the thing
  [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  removed and [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7 caps. A row whose closure needs its own approval doubles the touchpoints for every feature
  with an open question — and the question mechanism that already exists
  ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)) would
  then have a smaller, weaker sibling.
- **Blocking mark-ready while rows are open.** Rejected — §3 above; amends
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) for no
  benefit the signature does not already provide.
- **A new request-page "record the answer" route.** Rejected: a new route family (guardrail K3)
  and a second place where an answer to planning is recorded — the exact two-sources-of-truth
  shape [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
  §Rejected refused for approvals. The `planning_question` channel already records the answer once,
  routed, persona-checked.
- **Level-1 ratifies the closed set.** Rejected on temporality, not principle: level-1 resolves
  before planning drafts the packet, so the set it would ratify does not exist yet. The *pattern*
  (ratify at an existing gate) is kept; the gate is the one that signs the spec.

## Consequences

- **`packet_types.py`'s `feature_spec` optional_fields widens by two keys** — payload-only; the
  completeness invariant (`verify_packet_wiring`) is untouched because no producer/consumer call
  site changes.
- **Planning's payload composition gains two optional keys** (`agent_core/cli/plan_build.py`, and
  the hosted planning side that composes `dossier_learnings` today) — omitted when empty, per the
  A7 pattern. The planning LLM's structured output widens to carry the open rows; the closed rows
  are composed from recorded answers at re-draft, never invented.
- **The SPA renders the two keys on the `feature_spec` packet** (`PacketContents.tsx`'s per-type
  field map) — which puts the open rows in front of the Tech Lead at mark-ready with no new
  component and no new read path (the signer already reads the packet payload, ADR 0113 §2).
- **No migration, no route, no gate type, no verb, no admission change.**
- **The U12 boundary holds both ways:** nothing here writes a `dossier_learnings` row, and the
  `dossier_learnings` packet array gains no decision-row keys. A row closed *from* a learning
  references it by `origin_id`; the learning itself is never rewritten into a decision.
- **The `map/` reconcile set** (`map/04` data-contract row for the widened payload, `map/05` for
  the SPA surface) moves with the build, exactly as ADR 0189 recorded for U12 — no `map/` edit is
  made in the Mode A session (no code changed; N17).
