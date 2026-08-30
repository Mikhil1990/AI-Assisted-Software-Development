# 0062. Recommendations are their own record type — never an approval row

**Status:** Accepted
**Date:** 2026-08-30
**Unit:** S4 · spec [phase-b/26](../constitution/specs/phase-b/26-recommendations-as-record-type/spec-plan.md)
**Implements:** [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
("anyone may recommend; one person decides") and its consequence line *"A new record type
is needed: recommendations. Distinct from approvals, attached to a pending decision,
authored by anyone, never closing anything."*

## Context

ADR 0037 settled the product shape completely: display is open to the whole org, anyone
may attach a recommendation to a pending decision, and it is *input, never a signature* —
the same line [product-vision.md §6.3](../vision/product-vision.md) draws for agent
evidence, now drawn for human advice. Open visibility plus open recommendation is what
makes the narrow "one person decides" tolerable.

What ADR 0037 did not fix is the storage seam: a recommendation touches the relational
schema ([ADR 0007](0007-storage-is-a-single-module-with-a-backend-router.md) — both
backends mirror) and adds an HTTP surface, so the *how* needs a recorded decision even
though the *what* does not.

Two shapes were considered: a new `approvals.type` value (`recommendation`), or a
dedicated `recommendations` table.

## Decision

**A recommendation is its own `recommendations` table, and no gate-resolution path ever
reads it.**

- **`recommendations`** — `id` PK · `approval_id` (FK-shaped, the pending decision it is
  attached to) · `tenant_id` (denormalised from the approval's org) · `author_user_id` ·
  `author_email` (nullable, for display) · `body` · `created_at`. Added by Alembic
  revision `0021`, mirrored in both backends. Store helpers `create_recommendation` /
  `list_recommendations`, paired and re-exported from `db.py`.
- **`POST /api/approvals/{id}/recommendations`** — any org member (membership is the only
  check), CSRF-protected. `422` on an empty body; `404` if the approval is not the
  caller's org's; **`409` if the decision is not `pending`** — advice on a closed call has
  no effect and only muddies the record.
- **`GET /api/approvals/{id}/recommendations`** and a `recommendations` map
  (`{approval_id: [...]}`) on `GET /api/dossiers/{id}`, member-open like `claims`.
- **The SPA renders a recommendation as a distinct block** under each gate — a "💬
  Recommendation" line with author and timestamp, visually separate from the sign-off
  line `resolverLabel` produces — never styled as, or countable as, an approval.

## Rejected alternatives

- **A new `approvals.type = "recommendation"` row.** Rejected. Every path that resolves a
  gate — `_approve_dossier_gate`, `_maybe_open_closing_gate`, the dossier detail
  `approvals` list, `GET /api/approvals` — scans the `approvals` table. Putting
  recommendations there means every one of those call sites must now remember to filter
  the new type out, and the first one that forgets lets advice satisfy a gate or block a
  close. A recommendation must be *structurally* incapable of closing a decision, and a
  separate table is what makes that true by construction rather than by discipline. It
  also keeps the `approvals.patch_data` resume-point contract (§4 of
  [map/04](../constitution/product/map/04-data-contracts.md)) untouched.
- **Allow recommendations on already-resolved decisions.** Rejected for now — a resolved
  decision is a record, and letting new advice accrete under it invites "I said so at the
  time" confusion. Revisit if a real workflow needs post-hoc notes (they would be a
  different thing — a comment, not a recommendation).
- **A free `delegated_to` / weighting on a recommendation.** Out of scope — ADR 0037 is
  explicit that a recommendation carries no authority. Third-party delegation stays
  deferred (ADR 0050 VD7).

## Consequences

- `approval-model.md`'s long-standing `payload`/`thread` gap narrows: the org can now
  attach structured advice to a pending decision without it being a sign-off.
- Nothing in the gate-resolution logic changed, and that is the point — the "recommendation
  alone leaves the decision `pending`" guarantee is verified by test
  (`tests/agent_monitoring/test_recommendations.py`) and holds because the resolution path
  cannot see the table.
- S5 (queue aging / urgency) is unaffected — it also reads only `approvals` rows and
  timestamps.
