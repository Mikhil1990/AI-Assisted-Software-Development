# 0185. Gates open in sequence: one live step per request, the order is LLM-finalized at open-dossier, and no admin override exists

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0220](0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md) replaced §1 "one live step" (now one live stage, several signers at once) and §2 (the LLM sign-off ordering pass is retired).
**Date:** 2026-09-21
**Unit:** gap **G14** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `frontend-ux`
**Scopes:** spec [phase-b/57](../constitution/specs/phase-b/57-gates-open-in-sequence-one-live-step-per-request/spec-plan.md)
**Builds on:** [ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
(level-1 opens at intake), [ADR 0184](0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md)
§2 (decisions happen on the request page; the Inbox is summary + routing), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 (one owning persona; only that persona or the org admin acts), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§5 (admin = first substitute approver), [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 / [ADR 0109](0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
§1,§3 (the persona set is computed and ratified at level-1; `ux_intent`/`security_review`
conditional), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7 (the two unconditional human stops), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1 (a sign control never renders without the artifact it signs), [ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)
/ [ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
(auto-delegation), [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
(repo set + personas ratified together), [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
§2 (build evidence on `test_coverage`), [ADR 0179](0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md)
(per-repo merge-gate ledger holds close), [ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
(honest states, one primary action), [ADR 0183](0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
(the LLM-pass-with-fail-open-fallback posture this decision reuses).

## Context

After a request's scope is approved at level-1, `_open_ratified_persona_gates`
(`agent_monitoring/api/_helpers.py:4022`) opens **one gate per ratified persona simultaneously**,
and the downstream gates (`feature_spec_build`, `ui_review`, `feature_build_pr`, the closing
go/no-go) are opened by their own triggers. Nothing on the resolve path checks that *predecessors*
are resolved — ADR 0151's checks are about **who** may act, never **when**. An org admin — whose
Inbox shows every stakeholder's approvals — can therefore approve a build or test result before the
plan and sign-offs that should precede it, "and then the whole process is wrong."

The product owner's directive (2026-09-21, verbatim intent): **enforce the order server-side**;
**do not show an approval until it reaches that persona** — "even in that persona's inbox, otherwise
this will corrupt the pool. The Inbox is sacred." The admin always sees approvals, **but only the
one that is ongoing, not all of them**. A step that is not yet its turn must not appear in
**anyone's** Inbox, and must not be decidable. Opening the request page shows the **whole
sequence**, but steps that are not yet live carry **no sign-off controls**.

A stage/turn model already exists in two places that must stay paired: `request_summary`
(`_helpers.py:1408`, `_SECTION_ORDER = ("01","03","12","11","10")`, `_SECTION_PERSONA`,
`_DIRECT_RATIFY`) and `featureStages` / `yourTurn` in `frontend/src/pages/Dossier.tsx`. Any
sequence rule must live in **one** server helper both read — not a third copy.

## Decision

### 1. One live step per request, enforced server-side

At any moment a request has **at most one live human step**. A gate is *live* when its
approvals row exists and is pending; the sequence engine opens a gate **only** when the previous
step in the request's order resolves. Every resolve path refuses a gate that is not live — not by
filtering readers, but because the row does not exist (see §3).

One server helper owns "which step is live for this request" (and the full remaining order). Both
the resolve routes and `request_summary` read it; the paired `request_summary` /
`featureStages` / `yourTurn` logic becomes one source, not a third copy.

### 2. The order is dynamic, finalized by an LLM pass inside the `open-dossier` job

The order is **not a hardcoded constant**. The `open-dossier` job selects the proposed personas,
then an **LLM pass finalizes the sign-off order** for *this* request; the finalized order is stored
on the request (in the dossier's meta claims — no migration) and used by the sequence engine.

Boundaries of the LLM's authority, fixed:

- It orders the **human sign-offs only** (scope, UX intent, domain, tech lead, security, tests —
  the ratified persona steps). The **build chain stays fixed after them**:
  `feature_spec_build` (plan ready) → `ui_review` (when the diff touches UI) →
  `feature_build_pr` (merge decision) → the closing go/no-go. These are causal, not procedural —
  `ui_review`'s approval is what *creates* `feature_build_pr` (`_helpers.py:1150`), and the
  go/no-go only closes what is built (ADR 0094 §7). No LLM may reorder them.
- **Fail-open:** if the order pass fails, the sequence falls back to the default order —
  scope (§01) → domain (§12) → tech lead (§11) → tests (§10), matching the page's existing
  `_SECTION_ORDER` with `03` removed — and records the failure on the request, exactly the posture
  of the heading fallback ([ADR 0183](0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md) §3).
- **Level-1 ratification prunes, never re-orders.** The order is finalized once, at open-dossier
  time, on the proposed persona set. When the PM's level-1 approval ratifies a narrower set, steps
  whose persona was dropped (or marked `not_required`) are **skipped**; the stored order is not
  rewritten. Section `03` is never a turn — the PM's level-1 approval ratifies it
  (`_helpers.py:1355`, ADR 0151 §1's comment).

### 3. Just-in-time opening — the not-yet-live gate has no row (Approach A)

Gates open **just-in-time**: the next gate's approvals row is created only when its turn comes
(`_open_ratified_persona_gates` becomes "open the first live gate"; each resolve opens the next).
Consequences that fall out by construction:

- A not-yet-turn gate **cannot leak** into any Inbox, badge count, Home's "Needs you", or Activity's
  waiting rows — there is no row to leak. No reader of `approvals` needs to remember a filter; the
  "corrupt the pool" failure is impossible rather than prevented per-reader.
- `notify_approval_created` fires at the moment of opening — the notification arrives exactly when
  the step becomes live, never early.
- Grandfathered requests (§7) keep the old all-gates-open behavior; for them the helper reports the
  legacy shape and nothing changes.

**Approach B — keep opening all gates and filter visibility/decidability — is rejected.** It puts
the correctness burden on every future reader of `approvals` (the `GET /api/approvals` list, badge
counts, Home, Activity, every resolve route must each remember the filter). That is exactly how the
Inbox gets corrupted the next time someone adds a reader. The product owner's directive ("do not
show an approval until it reaches that persona") is satisfied by *absence*, which cannot drift, not
by *filtering*, which can. Display-only ordering is rejected for the same reason — a display rule
cannot stop a resolve route.

### 4. What "its turn" means at the edges

- **`not_required` persona:** skipped, never a turn (ADR 0100 §3 — the close condition already
  depends on `not_required` being resolved-for-close).
- **Conditional gate not in the ratified set** (`ux_intent`, `security_review`): same — skipped.
- **Unassigned slot:** the step is still the live one and the sequence waits there; the admin sees
  it and decides as first substitute (ADR 0045 §5). An unassigned slot never pauses the sequence
  *logic* — the turn is live, only the hand is missing.
- **Auto-delegated persona** (ADR 0038/0053): the sequence **waits for the agent's decision like
  any other**. When the gate's turn comes, the admin-enabled auto-delegation decides it
  (near-instantly), the audit trail names the agent, and the next step opens. An auto-decided gate
  never resolves ahead of its turn — a decision landing before its predecessors is precisely what
  this sequence exists to prevent.

### 5. When the journey bends

- **Send-back / rejection at step N:** the sequence **parks at N**. The sent-back step is the live
  step again until it resolves positively; later steps were never opened (nothing to close or
  reset); earlier approvals stay valid. A `planning_question` round (D16) is part of the live
  step's own decision — the sequence simply keeps waiting there.
- **Level-1 re-cut** (repo set or ratified personas change, ADR 0177): **completed steps stay
  valid** — frozen in place. Personas dropped at re-cut are skipped. Newly ratified personas are
  inserted by re-running the LLM order pass for the **not-yet-started steps only**; completed steps
  are never re-ordered.

### 6. No admin override — none

There is **no skip, no override, no escape hatch from the sequence — for anyone**, including the
org admin. A stuck request (a persona slot holder who has left, a deadlocked admin-requester) is
unstuck by **reassigning the persona slot** (ADR 0151 §1's path) — the admin's substitute authority
(ADR 0045 §5) then applies to the live step, in order. An override button would reintroduce the
out-of-order approval this decision makes impossible, with nothing but an audit line attached.

### 7. In-flight requests are grandfathered

Requests already in flight when this ships — every gate already open — keep working exactly as
today; the sequence governs requests submitted after it ships. No data migration, no re-sequencing,
no hiding or reopening of live decisions. A data migration would have to touch every pending
approvals row of every in-flight request and re-derive each one's position in a sequence that never
existed when it was submitted — cost with no product payoff. The discriminator is the presence of a
stored sequence on the request: no stored order → legacy behavior.

### 8. What the surfaces show

- **Request page:** the whole sequence is visible. The live step carries its sign controls
  (ADR 0113 §1 — artifact shown). Upcoming steps show label, owning persona, and
  **"waiting for \<earlier step\>"** — read-only, no controls, no artifact-less sign button — using
  the same `StageStrip`/Sessions vocabulary, all three surfaces (page, Sessions, Inbox) reading the
  one sequence helper so they cannot disagree.
- **Inbox / badge counts / Home "Needs you" / Activity:** fire and count **only the live step**.
  This is a stated acceptance criterion, not a hope: for a sequenced request, a non-live step must
  be uncounted everywhere because it does not exist as a row.
- The requester-admin deadlock message (ADR 0182 §4) still renders on the page for the admin who is
  also the requester — sequencing changes when a step is live, never who may act on it.
- Product-level gates (`profile_ratification`, `policy_guardrail`) are **not request-bound** and sit
  outside this sequence entirely (ADR 0184 §3).

### 9. Relationship to ADR 0039 (staleness is surfaced, never enforced)

Not a supersession — a boundary line. ADR 0039 governs **document staleness**: a signed section
going stale is surfaced, never blocked, and there is no blocking-edge budget. This decision governs
**gate ordering**: the sequence reads *resolution* (a gate resolved or a section ratified), never
staleness — a stale-but-resolved step does not re-open, and staleness annotations never advance or
hold the sequence. Ordering human decisions is sequencing; blocking on stale documents would be the
enforcement ADR 0039 forbids. The two coexist: the sequence says *which* decision is live; ADR 0039
says *what the signer is told* about the material in front of them.

## Consequences

- `_open_ratified_persona_gates`, `_maybe_open_closing_gate`, `dossier_gate_approvals`,
  auto-delegation, notifications, the direct-ratify sections and level-1 re-cut/withdraw are all
  re-walked by the spec's tasks; the close condition can no longer assume all persona gates were
  pre-opened.
- The LLM order pass is one more LLM call per request inside the open-dossier job — cost bounded,
  fail-open, recorded on failure (ADR 0183's precedent).
- The Inbox's truth ("only the live step") is now structural. Any future feature that wants to show
  upcoming steps must read the sequence helper's *planned* order, not invent a second one.
- Legacy requests and sequenced requests coexist on every surface; each renderer must handle both
  shapes (the spec's Review Notes name this).

## Rejected alternatives

- **Approach B — open all, filter visibility/decidability** (§3): correctness per reader; drifts
  the moment a new reader forgets the filter; the admin sees not-yet-live approvals in every query
  that forgot. Rejected in principle.
- **Display-only ordering** (the frontend renders steps in order but the server stays permissive):
  cannot stop a resolve route; the "whole process is wrong" failure survives a rendered
  representation. Rejected.
- **A hardcoded global order for everything, LLM excluded:** deterministic, but ignores that the
  right order of persona sign-offs depends on the request's kind and shape — the product owner
  explicitly chose a dynamic, per-request order finalized at open-dossier.
- **Admin skip with a recorded reason:** reintroduces the out-of-order hole (§6). Rejected.

## Amends / supercedes

Amends nothing; **narrows the reach of ADR 0151's silence** — its checks were always about *who*;
this decision adds the missing *when*, and records that the two together are the whole rule.

## Amendment 2026-09-21 — step zero

The order (§2) gains a **step zero**: the `open-dossier` pass. A gate is not decidable before its
predecessor, machine or human — so the level-1 scope decision is refused (409, "still being
prepared") until that pass has landed (`dossiers.primary_run_id` is set). The level-1 gate row still
opens at submission (ADR 0182 §1); only the *decision* waits. Found when a scope approve before the
pass landed 500'd on `approvals.tenant_id`; `create_approval` also now takes an explicit tenant so it
no longer depends on the run row existing.
