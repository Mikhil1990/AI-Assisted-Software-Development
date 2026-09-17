# 0104. Work is a human-written request carrying a kind label; the level-1 gate is its single intake decision; there is no workflow-definition layer

**Status:** Accepted
**Date:** 2026-09-07
**Amends (does not supersede):** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§2 — the level-1 gate gains the intake write-up and the kind label as inputs, and its eligible signer
set widens. §7's cap of **two** mandatory human touchpoints is *preserved* by this decision (§4 below),
which is the whole reason intake and dispatch are one screen rather than two.
**Amends (does not supersede):** [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§1 — `compute_required_personas` gains two inputs (the request text and the kind). Its over-inclusive,
human-ratified, never-self-applied shape is unchanged.
**Builds on:** [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
(the dossier is the work object), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the admin role), [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(read-and-propose), [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
/ [0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
/ [0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
(packets and the fail-closed admission boundary).
**Scopes:** unit **D15**; spec [phase-d/23](../constitution/specs/phase-d/23-the-work-request-and-its-kind/spec-plan.md).

## Context

An organisation does more than one kind of software work. A new feature, an enhancement, a bug, a
production incident, a security vulnerability, a technical-debt refactor, a hotfix and a regulatory
change are all real, recurring categories, and they do not want the same people.

This repo can express exactly one of them. `db.create_dossier(conn, dossier_id, org_id, product_id,
pr_url)` takes no field saying what kind of work this is; `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers`
takes a `pr_url` and nothing else; and the only surface that calls it is a button inside **repo
settings** (`agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx`), which is not a place
anyone goes to report a bug. Everything downstream of that call is a hand-written Python function
calling agents in a fixed order — `cmd_open_dossier`, `cmd_plan`, `cmd_build`, `cmd_level_2`, and the
`cmd_impact`/`cmd_correct` chain — and `agent_core/orchestrator.py::JobWorkerPool._run_job` is a
`subprocess.Popen(["agent-cli", <action>, *argv])` with no cursor, no dependency graph and no notion
of "what runs next."

The obvious reading of that is "we need a workflow-definition layer, and personas should anchor it."
This decision rejects that reading and says what is actually missing instead.

**Three of the layers such a design would introduce already exist here.** The artifact layer is
`agent_monitoring/packet_types.py` — six frozen types, each naming its producer persona-or-agent, its
consumer, and a dotted call site on both sides. The participation layer is
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md):
which personas a given feature requires is **already** computed per feature, over-inclusively, and
ratified by a named human at the level-1 gate, with every persona gate conditional on that set. "The
lifecycle is universal; participation is dynamic" is not a proposal here — it is what shipped on
2026-09-06.

**And the order does not actually vary.** Across the eight work categories above, the sequence is one
sequence with a different starting point and different steps omitted: an incident starts at SRE and
then runs the same order; a security patch starts at Security and then runs the same order. Making
that order data buys the ability to express one order.

**What varies is the entry point — and the entry point is precisely what has no representation.**

## Decision

### 1. Work is requested by a human, in writing, with a kind label. Nothing computes the kind

Any member of the org — any persona, not only an admin — raises a **work request**: a free-text
write-up of the problem plus a **kind** chosen from a dropdown. That pair is the intake.

**The kind is metadata a person attaches, never a value an agent derives.** This is not a convenience
preference. [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 forbids an agent reducing its own oversight, and the kind is exactly the field that would let it:
a pass that could label its own work `hotfix` would be a pass that could route itself around review.
A human types it, and their name is on it.

### 2. The kind vocabulary is bounded, with a real escape hatch

`feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance · other`.

Bounded, because an unbounded string cannot seed a computation or be reported on. `other` exists
because the list will be wrong for somebody, and a requester who cannot describe their work must not
be blocked at the door — `other` simply contributes no seed, and the write-up carries the whole load.

**A kind is a seed, not a rule.** It is an input to
`ProductUnderstandingAgent.compute_required_personas`, not a lookup table mapping kind → persona set.
A table would be the fixed-list failure ADR 0100 was written to end, re-introduced one level up: a
`bug` that touches payments and a `bug` that fixes a typo would be staffed identically. The kind tells
the computation what sort of thing this is; the write-up and the org's documents tell it the rest.

### 3. The write-up **is** the level-1 approval — intake and dispatch are one screen

A submitted request opens the existing `level_1_decision` approval, carrying the requester's text, the
requester's kind, and the computed over-inclusive persona set. The signer may edit the persona set
(ADR 0100 §3, unchanged) **and** may correct the kind before approving. On approval the dossier's
gates open for the ratified set, exactly as they do today.

There is no separate "admin accepts the request" step ahead of it. That was considered and rejected
(below): it is a third mandatory human stop, and it is the stop that would be in the way at 3am.

### 4. This preserves ADR 0094 §7's cap of two mandatory touchpoints

The two unconditional stops remain the **level-1 decision** and the **close-time drift check**. Intake
does not add a third; it adds *content* to the first. A request that has not been approved is not yet
a feature passing through a gate — it is a request, and the approval is what mints the work.

**A hotfix never skips level-1.** It gets a thin one: an empty ratified persona set is a legal answer
(ADR 0100 §3's dependency-bump path), so an urgent fix is one approve click by one person, not a form
filled in by two. Speed comes from the set being empty, never from the stop being absent.

### 5. Level-1's eligible signer set widens; any one of them resolves; the admin keeps books

`LEVEL_1_DECISION_PERSONA = "architect"` becomes an eligible **set** — `architect`, `product_manager`,
`tech_lead`, plus the org admin as the existing tier-1b substitute
([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5).
Deciding what work to do and who should review it is collaborative, and routing it to one slot is how
a queue stalls behind one person's holiday.

**Any one eligible signer resolves it. This is not a multi-signature gate.** The gate is *visible* to
several people and *actionable* by any of them; requiring all of them would be four mandatory stops
wearing one name and would defeat §4 outright. `approvals.resolved_by` records which of them acted,
as it does now.

**The requester may not resolve their own request.** The existing self-raise refusal
(`403 "Urgency is raised by another stakeholder, not the item's assignee"`) is the precedent; this is
the same rule at intake.

**The admin's role at intake is bookkeeping** — assigning persona slots, configuring the org, standing
in as substitute when nobody eligible can act. The admin is "whoever joined the org first"
([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)) and
may not be technical; making them the default decider on which engineers must review a payments
rewrite is not a role we are giving them.

### 6. Automatic analysis keeps running, and it never creates work

The PR-triggered Change Impact run, the `pr_review` gate
([ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)),
incident ingestion and the Track C read-only cloud passes all continue exactly as they ship today.
Nothing built is removed.

**They analyse; they do not open work requests.** "Nothing is automatically triggered" governs the
creation of work, not the act of looking. When an automatic pass finds something worth fixing, a human
writes it up and labels it, and that request goes through §3 like any other.

This is also how the reactive arc gets a participation model. It does not get its own copy of
`compute_required_personas`; it gets a front door that leads to the one that exists.

### 7. There is one persona roster, and it is authored once

The eight personas are currently hand-listed in **four** places that disagree:
`_helpers.py::DOSSIER_PERSONAS` (7) plus `ALLOWED_ORG_PERSONAS` (1),
`agent_core/agents/product_understanding.py::REQUIRED_PERSONA_VOCABULARY` (8, hand-copied), and
`docs/product/personas.md` (a *different* 8 — it carries `developer` and `platform_admin`, and carries
neither `architect` nor `ux_designer` nor `sre_ops`, both of which the code has had since D8/D10).
`persona_packet_type_map()`'s docstring already claims "a renamed persona needs no edit to a second
list," and that claim is false today.

One authored roster becomes the source: each persona's key, what it **owns**, and what it **does not
normally own** — "not normally", because every organisation has exceptions and a rule stated as
absolute is a rule people quietly break. Every runtime list derives from it.

**`security_compliance` joins the roster.** It is in no list today, code or docs, and two of the eight
work kinds (`security`, `compliance`) have no accountable persona without it. Adding it to the
vocabulary adds **no new unconditional gate** — every persona gate has been conditional on the
ratified set since ADR 0100 §4, which is what makes this cheap.

### 8. There is no workflow-definition layer, and this decision is where that is recorded

No DAG, no workflow table, no per-use-case pipeline, no `activity` entity between persona and packet,
and no workflow-authoring UI. The orchestrator stays a queue of `agent-cli` invocations.

**The condition under which this is revisited, named so the argument does not have to be re-run:** a
work kind arrives whose steps run in an order the existing lifecycle cannot express by omission — not
one that merely skips stages, and not one that only starts somewhere different. Until then, "we need a
workflow engine" is the expensive branch of a question this ADR answers.

## Rejected alternatives

- **A workflow-definition layer anchored on personas and skills** — the session's opening proposal.
  Rejected on three grounds. *(a)* It buys expressiveness for order, and order is the one thing the
  eight work kinds do not vary. *(b)* It duplicates ADR 0100, which already made participation data.
  *(c)* **It dissolves the newest invariant in this codebase.**
  `packet_types.py::verify_packet_wiring()` works because every producer and consumer is a dotted path
  that must statically resolve — a rename or an unwired seventh type fails loudly at the moment it
  stops resolving. Turn steps into rows and that check degrades to "does this row reference something
  plausible," which cannot tell you a step never ran. Trading a working fail-closed boundary
  (ADRs 0101/0103, three units of work, closed one day ago) for flexibility nobody has requested is a
  bad trade, and it is the specific reason this is a rejection rather than a deferral.
- **An `activity` entity between persona and packet.** Rejected as pure indirection *today*:
  `_helpers.py::persona_packet_type_map()` is literally `{producer_persona: type}`, so an activity
  layer would be 1:1 with the packet types it sits above. **Its condition:** one persona owes more than
  one artifact in a single lifecycle, or two personas can produce the same artifact type. Neither is
  true yet.
- **A kind → persona-set lookup table.** Rejected: see §2. It is ADR 0100's fixed list re-introduced
  one level up, and it would staff a payments bug and a typo bug identically.
- **The kind derived by Product Understanding.** Rejected: see §1. It is the field that would let a
  pass reduce its own oversight, which ADR 0100 §3 forbids.
- **Admin approves intake, then the architect does level-1.** Rejected: three mandatory human stops,
  overturning ADR 0094 §7, and the added stop lands on the least technical person in the org and in
  front of the most urgent work.
- **Level-1 becomes a multi-signature gate.** Rejected: four stops under one name. Collaboration is
  served by making the gate visible and actionable to several people (§5), not by requiring all of
  them.
- **Extending `compute_required_personas` into the reactive arc as a second call site.** Rejected in
  favour of §6 — one front door beats two implementations of the same computation, and the reactive
  arc has no dossier of its own to attach a ratified set to.
- **Stopping the automatic PR and incident analysis.** Rejected: it is a deletion of shipped behaviour
  and of the safety net this product's original wedge was built on.
- **Documentation-only: reconcile the four persona lists and correct the "six-agent closed loop"
  framing.** Rejected as insufficient. It is real work and §7 does it, but it leaves six of the eight
  work kinds with no representation in the product at all.

## Consequences

- `dossiers` gains the request text, the kind and the requester. One migration in the whole unit.
- `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers` gains a required kind and write-up; `pr_url`
  becomes optional, because a bug report is not a pull request. Intake gets a surface of its own
  rather than a button in repo settings.
- `compute_required_personas` takes two more inputs and its closed vocabulary grows by one.
- The four persona lists collapse to one authored roster with derived runtime constants; a fifth
  hand-written list becomes a review failure rather than a discovery.
- `LEVEL_1_DECISION_PERSONA` becomes a set, and the level-1 gate reaches more than one inbox.
- **What a customer sees change:** they can report a bug, an incident or a security issue as such,
  from a place that makes sense, and get an approver list sized to it. What they will *not* get from
  this unit is the ability to define their own process.

## Amendment (2026-09-17) — §5's eligible signer set is superseded by ADR 0151

[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 makes the level-1 decision the **Product Manager's** alone, with the org admin as substitute. §5's
requester rule and the admin-as-bookkeeper framing stand. Decided, not built (unit R19).
