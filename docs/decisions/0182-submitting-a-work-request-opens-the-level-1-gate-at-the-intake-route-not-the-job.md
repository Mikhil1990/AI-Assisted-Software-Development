# 0182. Submitting a work request opens the level-1 gate at the intake route — not at the end of a job; the scope button becomes its re-open

**Status:** Accepted
**Date:** 2026-09-20
**Unit:** gap **G11** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Scopes:** spec [phase-b/54](../constitution/specs/phase-b/54-submission-opens-the-level-1-gate/spec-plan.md)
**Amends (does not supersede):** [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§3 — the decision's *content* (a submitted request opens the `level_1_decision` approval carrying the
requester's text, kind and identity) was never in doubt; this ADR closes the **wiring** its first
implementation left open, and names where the opening happens.
**Builds on:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7 (two mandatory stops — this mints the first instead of leaving it unassembled, adds none),
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 (the proposed persona set is best-effort, fail-open, never blocks the open),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1/§2 (the Product Manager owns level-1; the requester may not resolve their own, even as admin),
[ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
§2 (the open-dossier job's default path clones nothing and calls no model for the sections),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surface, never enforce),
[ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 (the admin is the substitute).

## Context

ADR 0104 §3 says a submitted work request opens the existing `level_1_decision` approval. Verified
against the code on **2026-09-20** — it does not, and never did:

- The **only** creator of a `level_1_decision` approval is `POST /api/dossiers/{dossier_id}/level-1`
  (`agent_monitoring/api/_app.py:4521`), which demands a caller-supplied `feature_description` (422
  when blank). Its only UI caller is the "Work out the scope" button on the dossier page
  (`pages/Dossier.tsx:980`), disabled (`disabled={!desc.trim()}`) until somebody retypes a
  description into a "Describe the feature" textarea — while `dossier.request_text` renders six
  lines above it. `RaiseRequestModal` calls only `openDossier`; its own comment claims "that request
  IS the existing `level_1_decision` approval once it reaches level-1". Nothing reaches it. The
  regression ships with ADR 0176's product-scoped intake (spec phase-b/49): submission enqueues the
  `open-dossier` job and opens nothing human-facing.
- `cmd_open_dossier` (`agent_core/cli/dossier.py:29`) reads `_request_text` only to seed
  `_compute_and_store_required_personas`. The no-PR run report is a fixed string about sections; the
  PR-path report is the change-impact report. The request the run is *for* appears nowhere, so a
  normal 1-second no-PR run reads as "wrote no impact report". A persona-suggestion failure dies in
  `except Exception … logger.warning` (`dossier.py:290`) — the level-1 signer later sees a bare
  empty proposed set and cannot tell "nothing suggested" from "the suggestion pass failed".
- The deadlock case: the requester may not resolve their own level-1, even as admin (ADR 0104 §5,
  upheld by ADR 0151 §2). When the admin *is* the requester and no Product Manager slot is assigned,
  the admin is the only eligible actor (ADR 0045 §5 — one admin per org), the gate can never
  resolve, and the card says only "Waiting on the product manager or an org admin" to a room with
  no eligible person in it.

Already closed by earlier ADRs and **not re-asked here**: the approval must carry the requester's own
text, kind and identity (ADR 0104 §3 — the route already threads `request_text`/`work_kind`/
`requested_by` onto the dispatch, `_app.py:4560–4564`); who may resolve it and the requester bar
(ADR 0151 §1/§2); that automatic opening is not a third mandatory stop (ADR 0094 §7 / 0104 §4);
the intake contract and the job's clone-free default path (ADR 0176 §1–§2); the LLM-free dispatch
join and the fail-open persona pass (ADR 0100 §3 / 0176 §3).

## Decision

### 1. The intake submission opens the level-1 gate, at the route — never at the end of a job

`POST /api/orgs/{org_id}/dossiers` creates the `level_1_decision` approval **in the same request**
that creates the dossier, session and job — through one shared server-side helper that both it and
`POST /api/dossiers/{dossier_id}/level-1` call, so there is exactly one open path. The human
touchpoint exists from the moment the request is accepted, before the queue, the worker and the
persona pass have proven anything.

`feature_description` is **server-derived from the stored `request_text`** — never a caller field,
never a retype. The write-up is the approval (ADR 0104 §3); the dispatch join gets exactly the
requester's words. At open time the dispatch's `required_personas.proposed` is legitimately **empty**
— the job has not run yet — and that is ADR 0100 §3's fail-open shape working as designed, not a
defect.

When the `open-dossier` job computes the proposed persona set, it **refreshes the still-pending
approval's** `dispatch.required_personas` (a narrow store helper through the `db.py` seam, both
SQLite and Postgres). It never touches a resolved or superseded approval, and it never re-opens
anything.

The level-1 route gains one guard: a **409** when a pending `level_1_decision` approval already
exists for the dossier. Two pending gates on one dossier is a double-click bug, not a feature.

### 2. The "Work out the scope" button becomes the re-open

The textarea and its retype regression are deleted. The button — relabelled **"Re-open the
level-1 decision"** — calls the same route with no description, and is visible exactly when
`canAct` **and** the dossier's latest level-1 gate is not pending: both the never-opened case
(`level_1` is `null` — dossiers created before this fix, backfilled through this control, no
migration and no data fix-up) and the resolved case (a superseding level-1 re-decision, ADR 0100 §6,
whose consumers are ADR 0177 §1's repo re-cut and the history machinery at `_helpers.py:4066`,
which already exist). While a gate is pending the button is hidden — the decision actions on the
gate card are the only way to act.

Opening is not resolving: an admin-requester may open a superseding gate and is still barred from
resolving it (ADR 0151 §2, unchanged).

### 3. The run report names the request; a persona-suggestion failure is surfaced, never swallowed

The `open-dossier` run report **opens with the request it is for** — the request text, the kind,
and the PR reference when one was given — before its section/impact content. A 1-second no-PR run
reads as what it is: a request opened, sections pointed at stored rows, nothing to impact-yet.

A persona-suggestion failure is **recorded**, not only logged: the failure reason lands in the
stored proposed-personas payload (`suggestion_error`) and in the run report, and the level-1 card
renders it — "suggestion failed: \<reason\> — ratify by hand" — instead of a bare empty set. The
pass stays best-effort fail-open (ADR 0100 §3) and blocks nothing (ADR 0039's shape: surface,
never enforce). The requester's text and kind were already visible on the dossier page and in the
dispatch; this closes the run-page half.

### 4. The requester-admin deadlock is surfaced, never excepted

The requester bar stays absolute — no exception, no new state, no migration. When the only eligible
actors include the requester-admin and no Product Manager slot is assigned, the level-1 card says so
explicitly: the requester cannot resolve their own request — **assign a Product Manager slot**
(Settings → persona slots). Slot assignment is the admin's bookkeeping role (ADR 0104 §5), and it is
the release valve. The card's generic "Waiting on the product manager or an org admin" is replaced
by this message for the requester-admin viewer; a non-eligible, non-requester viewer keeps the
generic one.

## Rejected alternatives

- **Open the gate at the end of the `open-dossier` job.** Rejected: it re-couples the human
  touchpoint to the queue, the worker and the persona pass — a dead, queued or hung job re-creates
  this exact regression through a different door, which is the bug class being closed. The persona
  set is advisory and best-effort (ADR 0100 §3); the gate must not be.
- **Route opens; the job does not refresh the pending approval.** Rejected: the signer would see a
  permanently empty proposed set even after the computation succeeds. The refresh is a small,
  bounded write to a still-pending row.
- **Keep the button and its textarea for first-open (both roles on one control).** Rejected: with
  Decision 1 the retype serves nothing, and keeping it preserves the regression on every legacy
  dossier the button touches.
- **Drop the button entirely** (re-open via API only). Rejected: ADR 0100 §6's superseding
  re-decision and ADR 0177 §1's repo re-cut were built for humans at this screen; an API-only path
  strands them.
- **An admin-requester exception when no other eligible signer exists.** Rejected: it carves
  self-approval into the one gate the requester rule exists to protect (ADR 0104 §5, ADR 0151 §2),
  and needs a superseding amendment to boot. The deadlock is bookkeeping-shaped (no PM slot), so
  the fix is bookkeeping: assign the slot.
- **Auto-kill or bounce back a deadlocked request.** Rejected: it destroys the request text and
  history to save a card message, and punishes the org for an unassigned slot the card can simply
  name.
- **A data fix-up / migration for pre-fix dossiers that never opened a gate.** Rejected: the
  re-open control (Decision 2) covers them one click at a time, with the approver looking at each;
  there is no stored state to migrate.

## Consequences

- **One open path, two callers:** the intake route and the re-open button both reach
  `compute_level_1_dispatch` + `create_level_1_decision_approval` through one server helper; the
  intake response names the created `level_1_approval_id`.
- **The level-1 route's body stops requiring `feature_description`** — an empty body is legal; the
  description is always the dossier's own `request_text`. The SPA's `openLevel1Decision` loses its
  description argument.
- **A pending-approval 409** on the level-1 route — the first guard on a route that previously
  created a gate unconditionally.
- **The proposed-persona refresh is a new, narrow store write** (pending `level_1_decision`
  approvals only, both stores).
- **The run record and the level-1 card gain content, never gates:** the request header in the
  report, the `suggestion_error` note, the deadlock message. Nothing new blocks; ADR 0094 §7's two
  stops are untouched.
- **The docs reconcile set** (`map/05` §2's intake and level-1 rows, `map/03`'s request→level-1
  flow row, workflow 02's rows 1–3, `docs/product/approval-model.md`'s level-1 open description)
  moves with the build, carried by spec phase-b/54's task files — this ADR decides; those rows
  describe today's code until the code changes.
- **No migration.** No column, no table, no backfill script.
