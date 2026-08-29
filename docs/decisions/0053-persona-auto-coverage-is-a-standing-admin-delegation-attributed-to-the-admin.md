# 0053. Admin-enabled auto is a standing per-feature delegation, attributed to the enabling admin; the consultant tier stays deferred

**Status:** Accepted
**Date:** 2026-08-30
**Implements / narrows:** [0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)
(tier 3 — admin-enabled auto). ADR 0038's tier order, its accountability line, and its two binding
consequences are unchanged; this ADR says *how tier 3 is built* and records that tier 2 is not.
**Builds on:** [0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the `admin｜member` role; the admin is tier 1b, built by S3),
[0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(`_require_assigned_or_substitute`, the substitute-by-inference render),
[0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, not enforced — no precondition on coverage fallback),
[0005](0005-llmclient-protocol-as-model-agnostic-seam.md) (the model seam).
**Unblocks:** unit **S6** — spec [phase-b/17](../constitution/specs/phase-b/17-persona-coverage-fallback/spec-plan.md).
Last link of the **S1 → S3 → S6** chain.

## Context

[ADR 0038](0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md) gave a
persona slot three tiers of coverage. [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
§6 inserted a fourth (tier 1b, the admin as substitute), which **S3 built** — `_require_assigned_or_substitute`
lets any org admin resolve any dossier gate, flagged as a substitution by inference. What is still
absent is **tier 3**: a persona turned to *auto* for one feature, where a SOTA model's recommendation
stands under a delegation the admin signed in advance.

ADR 0038 fixed the hard part — the accountability line — and left the mechanism open:

> The ratifying human in auto mode is the admin, in advance. … Each auto-decision is attributed to
> that delegation and to the admin who signed it — not to the model.

and its two binding consequences:

1. an auto-decision **must name the human who enabled it**;
2. an auto-enabled slot / decision **must render visibly differently** from an individually-considered
   sign-off.

Three things had no home yet: **where the delegation is recorded** (it must survive the admin later
turning auto off), **what produces the recommendation and what writes the resolved approval**, and
**how the record distinguishes an auto decision from a tier-1b substitute** — both are "an admin
resolved a slot they do not hold", so S3's inference cannot tell them apart. This ADR settles those,
and records that tier 2 (paid consultant) is deliberately not in S6.

## Decision

### 1. The consultant tier (ADR 0038 tier 2) is deferred, with a record

S6 builds **tier 3 only**. The paid-consultant tier is not built and not specified here.

ADR 0038 already named why: it is *"an operational commitment, not just a feature"* — staffing,
pricing, qualification, and the context-surface question (a consultant may need to see more than
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)'s per-run cache holds) are all
unanswered, and none is a coding decision. It becomes its own unit when the business case is real.
Until then the fallback order in practice is: **assigned human → admin substitute (1b) → admin-enabled
auto** — tier 2 is skipped, exactly as ADR 0045 §6's order allows when the org has not subscribed to
consultants.

[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) / ADR 0050 §4
**third-party delegation** ("the admin grants decision rights to a *different* named member for one
gate") also stays deferred: tier 1b already covers "the assigned person is absent" with an accountable
human, and it needs a `delegated_to` concept the `approvals` schema does not have. Recorded, not
dropped.

### 2. Auto is a standing delegation, per persona, per feature — stored in its own table

Turning a persona to auto is **an admin act**, recorded in a new table
`dossier_persona_delegations` — one row per `(dossier_id, persona)`, carrying `enabled_by` (the admin's
`user_id`), `enabled_at`, and an optional `model_ref`. Admin-only routes
`POST /api/dossiers/{id}/auto-delegations` and `DELETE /api/dossiers/{id}/auto-delegations/{persona}`
create and remove it.

`dossiers.claims_json` is **not** overloaded with a sentinel (`"auto:<uid>"`). Every reader of
`claims_json` — `_require_assigned_or_substitute`, `_maybe_open_closing_gate`,
`set_pending_approvals_assignee`, `_dossier_claims` — expects a bare `user_id`; a sentinel would write
a non-existent assignee onto pending approvals and force each reader to learn the encoding. The
accountability line (`enabled_by` must be recoverable) is a poor fit for a `{persona: string}` map and
a clean fit for a row with named columns. A dedicated table also lets the delegation carry
`enabled_at` / `model_ref`, which the sign-off record needs and a sentinel cannot hold.

**One migration** (`0020_dossier_persona_delegations`), both backends, one Alembic revision. This is
the first Track-S unit since S1 to add schema; it is unavoidable — the delegation is durable state
with named fields, and there is nowhere existing to put it.

### 3. Auto covers the three approval-backed dossier gates only; sections 11/12 are deferred

Auto applies to `feature_scope` (Business Stakeholder), `feature_spec` (Product Manager), and
`test_coverage` (QA/Test Owner) — the gates backed by an `approvals` row, which is where the
recommendation payload and the `resolved_by` attribution live.

Sections **11 (Tech Lead)** and **12 (Domain Expert)** ratify as a plain `sections_json` status flip
with **no approvals row** (D5's "ratification without a gate"). There is nowhere to hang the
accountability payload without more schema, and they are the lower-stakes sections by design. Auto for
11/12 is **deferred with a record**; it is added when a unit gives those flips a durable decision
record.

### 4. A background job produces the recommendation and resolves the gate — fail-closed

Model calls do not run in the API request path (no agent does). Enabling auto, or a covered gate
opening while auto is enabled, **enqueues a job** — `agent-cli auto-persona-decision
--dossier-id --persona --org-id --approval-id`. The job:

1. loads the dossier's section context for that gate;
2. asks the configured `LLMClient` ([ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) —
   provider is config, never hard-coded) for a **recommendation**: a verdict (`approve` | `reject`)
   and a rationale;
3. writes the recommendation onto the approval's `patch_data` payload —
   `{"auto": true, "enabled_by": <admin uid>, "model": <model id used>, "verdict": ..., "rationale": ..., "recommended_at": ...}`;
4. resolves the approval through the **same code path a human uses** (`approve_approval` /
   `reject_approval` with a synthetic admin identity), so section-flipping and
   `_maybe_open_closing_gate` behave identically, with `resolved_by = enabled_by`.

**Fail-closed.** If the model call errors, the job records the failure and **leaves the gate
pending** — it never approves or rejects on error. (Contrast P2/P5's *fail-open* spool, which is about
telemetry, not decisions. A decision that cannot be made is left for a human.)

### 5. Attribution: `resolved_by` is the admin; auto-ness is recorded on the approval payload

- `resolved_by = enabled_by` — the admin who signed the delegation. Consequence 1 of ADR 0038 is
  satisfied directly: the sign-off names a person.
- **Auto vs substitute vs individual** is read from `patch_data.auto == true`, set by the job in
  step 3. No `approvals.resolved_via` column: S3 VD5 said add one "only if a later unit needs to
  *query* substitutions directly" — S6 needs to *display* the distinction, not filter on it in SQL,
  and the payload already carries it. A reporting unit that needs SQL-level filtering adds the column
  then.
- The delegation row is **not** the source of truth for a past decision — it can be deleted when the
  admin turns auto off. The approval's payload is the durable record; it stands even after the
  delegation is removed.

### 6. The admin has broad latitude — no preconditions, and a human can always override

Consistent with [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
("surfaced, not enforced"):

- Enabling auto has **no precondition** — the slot need not be uncovered, and no staleness clock must
  elapse. The admin judges that AI can carry this decision on this feature (ADR 0038: "where they
  judge that AI can carry that particular decision").
- The admin may turn auto **on and off freely**, per persona, per feature.
- An assigned human (or an admin substitute) can still act on a gate that auto has not yet resolved,
  and can **re-open / re-decide** any decision through the normal staleness path — auto does not lock
  anyone out.
- Auto is never a default and never global (ADR 0038, unchanged).

## Rejected alternatives

- **A `claims_json` sentinel (`"auto:<admin_uid>"`).** Decision 2 — breaks every bare-`user_id`
  reader, writes a phantom assignee onto pending approvals, and cannot hold `enabled_at` / `model_ref`.
- **Resolve the gate synchronously in the API route.** Rejected — no agent runs a model call in the
  request path; it would also require model config in the API process and make the enable route's
  latency a model round-trip.
- **An `approvals.resolved_via` enum column now.** Rejected for S6 — the payload carries the fact and
  S6 only displays it (S3 VD5's rule). Revisit when a unit must filter substitutions/auto in SQL.
- **Auto also drives sections 11/12.** Decision 3 — no approvals row means nowhere to record the
  accountability payload; deferred rather than bolted on.
- **The AI ratifies as a persona in its own right.** Already rejected by ADR 0038 — it removes the
  accountable human. Unchanged here.
- **Fail-open (auto-approve if the model is unreachable).** Rejected — that is timeout-consent by
  another name (ADR 0038, ADR 0039). A decision that cannot be produced stays pending.
- **Build the consultant tier now.** Decision 1 — it is an operational commitment with no pricing,
  staffing, or context-surface answer; not a coding decision.

## Consequences

- **Unit S6 is Mode B — buildable.** Spec [phase-b/17](../constitution/specs/phase-b/17-persona-coverage-fallback/spec-plan.md),
  three task files: (01) the delegation table + migration `0020` + the enable/disable routes;
  (02) the `auto-persona-decision` job + its enqueue triggers; (03) the `Dossier.tsx` auto state and
  the distinct resolution render.
- **One migration** (`0020_dossier_persona_delegations`) — the first Track-S schema change since S1.
  Rebase onto the current head (`0019_session_dossier_binding`, from P5 `tasks/03`).
- **New table:** `dossier_persona_delegations(dossier_id, persona, enabled_by, enabled_at, model_ref,
  PRIMARY KEY (dossier_id, persona))`, both backends.
- **New routes:** `POST /api/dossiers/{id}/auto-delegations`, `DELETE /api/dossiers/{id}/auto-delegations/{persona}`
  (admin-only). `map/05-surface-map.md` updated by the implementation.
- **New CLI subcommand / job action:** `agent-cli auto-persona-decision`. `map/03-runtime-flows.md`
  gains the auto-resolution flow.
- **`GET /api/dossiers/{id}`** response gains an `auto_delegations` field (`{persona: {enabled_by,
  enabled_at}}`) so the SPA can render the auto state.
- **ADR 0038 open question #16** is unchanged by S6 — its *escape-hatch* half was answered by ADR 0038
  and its *budget* half closed by ADR 0039. S6 implements the escape hatch's tier 3; it opens nothing
  new. A dated note is added to [open-questions.md](../vision/open-questions.md) §16 to that effect.
- **The consultant tier and third-party delegation remain recorded deferrals**, not silent drops
  (Decision 1).
