# 0187. The dossier page shows the work object — every section card renders the document its step acts on

**Status:** Accepted — decided 2026-09-21 (Mode A, unit **U10**). Spec
[phase-b/58](../constitution/specs/phase-b/58-the-dossier-page-shows-the-work-object/spec-plan.md)
(its own Status line is the home for build state).
**Date:** 2026-09-21
**Stream:** `frontend-ux`
**Builds on:** [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1/§5 (a sign control never renders without the artifact; a re-sign is a delta review),
[ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
§3 (fail-open display, fail-closed gates), [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
§8 (the request page shows the whole sequence; one sequence source),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(who may act — unchanged), [ADR 0168](0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md)
(stale sign-offs withdraw; surfaced, never hidden), [ADR 0145](0145-product-is-one-five-step-guided-flow-and-a-derived-section-is-changed-by-a-note-the-model-reads.md)
(never colour alone), [ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
(open-dossier drafts nothing per dossier — this unit only reads what exists),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (staleness
surfaced, never enforced; no timers, no age bands), [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
§1/§2 (§11's product-scoped text; build evidence attaches to the `test_coverage` gate),
[ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
(honest states), [ADR 0184](0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md)
§2 (decisions happen on the request page).

## Context

Found by the 2026-09-20 dossier review (`docs/status/frontend-ux.md`, that date): the request page
renders the *governance* of a dossier correctly — statuses, sequencing, assignee controls, verbs,
all per ADR 0185/0151/0168 — but not the *work object*. Read against `Dossier.tsx` (all 1773
lines): of the five section cards (§01, §03, §12, §11, §10), only §03 renders an artifact (the
latest `feature_spec` packet through `PacketContents`) and only §01 renders content (the RICE
block). §12/§11 — the direct-ratify sections — render status and controls only: a signer holding
the live §12 step is asked to Sign off "Business terms" with zero business terms on screen. That
is an ADR 0113 §1 violation the S7 pass never retrofitted onto the direct-ratify sections.

Secondary findings, all read from code: empty states are passive dead ends ("No value estimate
yet. It appears once the impact check has run." — no actor, no button, no link); `primary_run_id`
is used only as a boolean, so run, session and baseline provenance is unreachable from the page;
one tautological status line states the ratified badge twice; a sequenced open request renders two
stacked stage strips; and the collapsed Evidence card shows "0 documents" while
`fetchRequiredPackets` already knows which required documents are missing, unsigned or thin, and
for whom.

## Decision

### 1. Every section card shows the document its step acts on — all five artifacts are already stored

ADR 0113 §1 applied to the dossier's five cards. No artifact is drafted, re-derived or summarised
for display ([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§2 — rendering never changes what is signed), and every one is reachable by a read that exists
today; a task that finds it needs a write has found a gap in this ADR's premise and stops
([ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
stands — the page reads, never writes sections):

| Card | Artifact shown | Where it lives |
|---|---|---|
| §01 What this product does | The request text and the advisory value estimate (RICE + risk line) | Already render — the request text is the object the `feature_scope` gate decides on; no new artifact |
| §03 What this change affects | The latest non-superseded `feature_spec` packet | Already renders (`PacketContents`) |
| §12 Business terms | The product-scoped §12 baseline text the dossier marks for review | `baseline_sections` row for the dossier's `product_id` (ADR 0169's anchored change list) |
| §11 Risks | The product-scoped §11 baseline text | `baseline_sections` row (ADR 0136 §1 — derived from mirrored incidents) |
| §10 Test results | The Feature Build run's test evidence the live `test_coverage` gate carries | The gate's `patch_data.build_evidence` (run id + report; ADR 0136 §2, ADR 0073's attach-not-merge shape) — it rides the dossier's `approvals` payload today and is simply never rendered |

A missing artifact is said the way ADR 0113 §1 and
[ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
§3 require — plainly, verbs unaffected, never a silently thinner card. §1's empty-state contract
(§3 below) governs what the saying must contain.

### 2. A re-presented §11/§12 section leads with the delta against the product's last signature

ADR 0113 §5's pattern, with the only derivable "before". A dossier's §11/§12 sign at most once
per request (send-back works only from `pending_review`; nothing returns a ratified section to
pending), so there is no per-dossier prior signature to diff against. When the product's baseline
section has moved since its last product-level signature, the card leads with
"what changed since it was last signed" — the diff of that section's latest resolved
`section_ratification` snapshot against the current text, the same snapshot source and the same
diff the delta route's pending-gate fallback already uses. No snapshot (never signed at product
level) means no delta and the full current text — ADR 0113 §5's first-ratification branch, not a
failure. The delta is surfaced, never enforced ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)):
it never gates the sign control and never delays a sequence.

### 3. Every empty state names the actor who can change it and links where it is produced

A passive dead end ("it appears once…") is a state the page renders but does not explain. Every
empty state on this page carries: **who** can move it forward (a persona, by name, per
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)'s
ownership), and a **link to the place that produces it** — or, when that place has no in-product
affordance, an honest why-line that says so instead of a link that pretends. The enumerated
states, from code:

| Empty state | Actor who can change it | Link / honest why |
|---|---|---|
| §01 no value estimate | The open-dossier pass (a system run, fail-open) | The primary run (run detail). Run failed → say so, link the run. Still preparing → the existing "Preparing the request…" state (ADR 0185 amendment) |
| §03 no spec yet | The Tech Lead's planning run, which writes the packet when the plan is marked ready to build | The bound session (the live view of that work) |
| §10 waiting for build | The build chain — runs once the plan is approved | The bound session |
| §10 waiting for PR | A PR is attached to this request by the work itself; the page offers no affordance to paste one | Honest why: no PR was given when the request was opened; §10's evidence arrives when a build run against a PR exists |
| §12/§11 baseline section not derived | An org admin, by re-running understanding on Product | The Product page |

This is a product rule, not a copy pass: it binds every future empty state on this page.

### 4. Provenance is reachable from the page

A signer can reach, in one click, the three things their decision stands on:

- **The run** — `primary_run_id` links to run detail; the `test_coverage` gate's
  `build_evidence.run_id` links from the §10 card. Route: the existing `/orgs/:orgId/runs/:runId`.
- **The session transcript** — the bound session, the live view of the work producing the
  artifacts. Route: the existing `/orgs/:orgId/sessions/:sessionId`; the id is read from the
  dossier↔session join the server already resolves for the digest.
- **The baseline section being amended** — each baseline-backed card (§11/§12, and the product
  context of §01/§03) links the section on the Product page, so "what the product says today" is
  one click from "what this request amends".

Nothing here is a new surface: every route exists; the only change is that the links render.

## Rejected alternatives

- **Draft §11/§12 text per dossier at open time so each card has "its own" artifact.** Rejected —
  [ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md):
  open-dossier drafts no section text per dossier; 01/03/12 are marked for review against
  already-derived product rows, and re-introducing per-dossier drafting recreates the
  alternate-overwrite defect G4b removed.
- **A per-dossier §11/§12 snapshot so the delta has a per-request "before".** Rejected: it needs a
  version stamp the dossier does not store (a migration or a new claim) to record what a signer
  *saw*, when the product's last signature is the durable, already-stored anchor for the same
  question.
- **Rendering the §01 baseline text on the §01 card.** Rejected for now: the `feature_scope` gate's
  question is *worth building* — its artifact is the request and the estimate. The product's §01
  stays one click away (§4's baseline link); turning the card into a second copy of the product
  page doubles the surface a redraft can make lie.
- **An LLM-written summary per card.** Rejected —
  [ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)'s
  reason unchanged: a model call in the path of an oversight decision.

## Consequences

- The dossier read payload gains the section text as a composed, read-only `section_artifacts` map
  plus the bound `session_id` — additive response fields, no migration, no new route, no store
  change (implementation shape recorded in the spec's Verified Decisions).
- The five cards render their artifacts before their controls; the collapsed Evidence card leads
  with the owed documents; a sequenced open request renders one strip (the sequence's —
  [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
  §8's surface; the five-stage feature strip remains for grandfathered and closed requests).
  These are within this ADR's intent; their mechanics are spec-level.
- Gate-to-gate learning (unit U12) reads these same artifacts; nothing here pre-empts it — this
  unit only makes what exists visible.
- The §11/§12 staleness case this ADR surfaces (product section moved since its last signature)
  does not re-open, withdraw or delay anything — the signature stands until ADR 0168's
  withdrawal or D3's flagging, which are unchanged.
