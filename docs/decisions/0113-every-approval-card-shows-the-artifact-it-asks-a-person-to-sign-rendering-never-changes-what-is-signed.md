# 0113. Every approval card shows the artifact it asks a person to sign; rendering never changes what is signed

**Status:** Accepted — decided 2026-09-11 (Mode A, unit **S7**). Spec
[phase-b/37](../constitution/specs/phase-b/37-the-signer-sees-what-they-sign/spec-plan.md) (built
2026-09-11; its own Status line is the home for build state).
**Date:** 2026-09-11
**Builds on:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) /
[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) (one shell, the same
content and the same defaults for every member; anyone may recommend),
[ADR 0062](0062-recommendations-are-their-own-record-type-never-an-approval-row.md) (recommendations
are their own record type), [ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
(the `ui_review` card shows the change — **this ADR generalises its first sentence to every gate** and
leaves its Stage B untouched), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the hosted app never executes), [product-vision.md §6.1](../vision/product-vision.md) (re-ratification
is a delta review, not a full re-read).

## Context

Every persona in [personas.md](../product/personas.md) decides by reading an artifact an agent
produced. On 2026-09-11 the approval surfaces were read against the code, and four of them ask a
person to sign something the screen does not show them:

| Surface | What the signer is asked | What the screen shows |
|---|---|---|
| `cloud_change` card (SRE / Ops, [hitl row 11](../product/hitl-decision-model.md)) | Is this cloud change sanctioned? | **A title and a PR link.** `POST /api/cloud-proposals` stores the whole `ChangeProposal` in `patch_data`; `Approvals.tsx` has no branch for the type, so none of it renders |
| Packet **Sign** button (`Dossier.tsx::PacketInspector`) | Sign this `feature_spec` / `test_plan` / `deployment_view` | Type, version, producer, status. The payload — `spec_markdown`, `cases`, `resources` — is already on the client and is not rendered |
| `section_ratification` card | Sign this arc42 section | Only a delta, and only when one exists. A first ratification shows no text at all |
| Dossier `feature_spec` gate (hitl row 4) | Does the spec match intent? | Status and assignee; no spec |

Everywhere an artifact *is* shown, it goes through one `<pre className="report">` whatever it is —
markdown specs and digests as monospace source, unified diffs as uncoloured text. Whether the SPA
should take a markdown dependency has been an open item in the `frontend-ux` ledger (**B2**) since
2026-09-09, deferred twice. The baseline prompts for §03, §10 and §12 ask the model for markdown
**tables**, so the documents personas ratify are exactly the ones a `<pre>` mangles worst.

[ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
fixed this for one gate ("the `ui_review` card shows the reviewer what changed, in their terms").
The same failure exists on four more, and a per-gate fix every time a persona complains is how it got
this way.

## Decision

### 1. A sign control never renders without the artifact it signs

Every approval card and every sign control shows the artifact its decision ratifies or causes, drawn
from data **already stored** (`patch_data`, a packet's `payload_json`, a baseline section's `text`).
This becomes rule 6 of [approval-model.md § Rules for adding a gate](../product/approval-model.md):
a new gate type ships with its card, and the card shows what is signed.

This is a rule about how a card is **built**, not a new gate condition. When the artifact cannot be
loaded at view time — a failed read — the card says so plainly and its verbs stay usable. That is
[ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
§3's asymmetry applied unchanged: *whether* a gate opens and resolves is fail-closed; *what the card
shows* is fail-open and visible. A card that silently hides a load failure is the defect.

### 2. Rendering is presentation only — the signed object is unchanged

The packet payload, the section text and the proposal are signed **as stored**. Nothing is
re-derived, summarised, reformatted or filtered server-side to make it presentable, and no model call
sits between the artifact and the reader — the reason
[ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
rejected an LLM summary on the `ui_review` card applies unchanged. The raw source stays one click
away, behind a disclosure.

### 3. Agent and customer text renders as formatted prose, never as live HTML

Markdown renders as markdown (tables included); unified diffs render per file with added and removed
lines distinguished; JSON stays JSON. **Raw HTML embedded in any rendered text is never executed or
injected** — a `customer_upload` packet is untrusted input, and an agent's output is not a trusted
template. The library choices are implementation, recorded in the spec's Verified Decisions.

### 4. One card for every viewer

What a card shows, and what is expanded by default, is the same for every member
([ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) /
[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)). No rendering path or
default varies by the viewer's persona or role. **This rules out persona-keyed "summary first for
business roles, detail first for technical ones" layering** unless a later ADR supersedes 0037's
display rule; a control each viewer chooses for themselves is not ruled out here, and is left to
unit A7.

### 5. Re-ratification leads with the delta; a first ratification shows the text

A superseding `section_ratification` (one opened by staleness propagation) keeps the delta as its
lead, with the full current text behind a collapsed disclosure — [product-vision §6.1](../vision/product-vision.md)'s
"a delta review, not a full re-read". A first ratification has no delta and shows the section text
itself.

### 6. Recommendations appear wherever a decision appears

The S4 recommendations ([ADR 0062](0062-recommendations-are-their-own-record-type-never-an-approval-row.md))
render on **every** Inbox card, not only on Dossier gates — any gate type, flat, posting only while
the decision is pending. ADR 0062 is unchanged: no threading, no reply chains, no post-resolution
comments. **The `planning_question` thread is not generalised into a comment system**: it is an
agent's question whose answer re-runs the producer
([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)),
and a human comment has nothing to re-run.

### 7. What this does not decide, named so it is not read as decided

- **A per-resource cloud plan** (add / change / destroy, before → after per attribute). Not a
  rendering change: `ChangeProposal` has no per-resource structure and the live inventory handed to
  the Infrastructure agent carries only `{symbolic_name, resource_type}` — no "before" values exist
  anywhere in the pipeline. Catalogued as unit **R18**, with its open decisions.
- **A plain-language layer and agent-proposed options on every artifact.** An agent-output shape
  change across the producing agents, not a rendering change; options cannot be generated at
  review time because the hosted app never executes
  ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md); ADR 0083's hosted pass
  is a named, connect-time exception). Catalogued as unit **A7**, with its open decisions and the
  constraints above.
- **ADR 0110 Stage B** (screenshots) — stays where ADR 0110 put it: specified, unscheduled.
- **The Platform Admin review inbox** — a separate auth boundary with no gate producer
  (`platform_rollout` ⬜); a missing gate, not a missing card.

## Rejected alternatives

- **Fix each gate when its persona complains.** Rejected: that is how four signing surfaces came to
  hide their artifact while one (`ui_review`) had a whole ADR. A rule every new gate inherits is
  cheaper than a series of rediscoveries.
- **An LLM-written plain summary on each card, generated hosted-side.** Rejected — a model call in
  the path of an oversight decision (ADR 0110's reason), and a hosted execution ADR 0015 forbids.
- **Summary-first for business personas, detail-first for technical ones.** Rejected under
  [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) (§4 above).
- **Generalise the `planning_question` thread into comments.** Rejected (§6).
- **Threaded replies on recommendations.** Rejected for now: a migration in both backends plus an
  amendment to ADR 0062, for a workflow nobody has asked for. Revisit on a real request.
- **Render stored HTML as-is.** Rejected (§3) — untrusted input.

## Consequences

- [approval-model.md](../product/approval-model.md) gains rule 6 (§1).
  [hitl-decision-model.md](../product/hitl-decision-model.md) rows 4 and 5 — the screen half — and
  row 11's card are scheduled under unit S7.
- **Two frontend dependencies** are added by the spec (markdown + GitHub-flavoured tables). The
  `frontend-ux` ledger's **B2** is answered by this decision.
- **No migration, no new route, no backend or agent change.** Every artifact named above is already
  stored and already reachable by an existing read route. A task that finds it needs one has found a
  gap in this ADR's premise and stops.
- The `ui_review` card is unchanged — ADR 0110 Stage A already meets §1.
