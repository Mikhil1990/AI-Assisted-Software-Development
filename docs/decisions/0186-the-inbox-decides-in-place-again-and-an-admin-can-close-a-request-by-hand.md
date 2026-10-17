# 0186. The Inbox decides in place again, and an org admin can close a request by hand

**Status:** Accepted **Changed 2026-10-18 (owner review):** [ADR 0211](0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) reverses §1: the Inbox shows one row per request with no in-place Approve; only the admin close-for-good stays.
**Date:** 2026-09-21
**Unit:** follow-up to G14 · stream `frontend-ux`
**Amends:** [ADR 0184](0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2 (the Inbox card carries no decision buttons for a request-bound gate) — 0184 itself is not edited.
**Builds on:** [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5.

## Context
The product owner, using the shipped phase-b/56: removing Approve / Send back from the Inbox for request-bound
gates took away the quick path they relied on, and an old request that will never reach its go/no-go had no way to be closed from the UI.

## Decision
1. **A request-bound Inbox card keeps its summary and the "Open the request to decide" link, and the in-place decision buttons return for every gate except `level_1_decision`** (whoever may decide still sees them; ADR 0151's server rules are unchanged). The scope decision stays summary + link only, because approving it from the Inbox would skip the persona/repo ratification ADR 0177 built — the request page is where that happens. The request page decides every gate, and a §11/§12 sign-off there can be sent back with a reason (`POST /api/dossiers/{id}/sections/{section}/send-back`: recorded on the request, the section stays `pending_review`, nothing advances).
2. **An org admin can close a request by hand**: `POST /api/dossiers/{id}/close`, admin only, cookie session only (no PAT), a reason is required, `409` if already closed. It withdraws every still-pending gate on the request (`rejected`, decision `kill`), closes the dossier and its bound session, and records a `killed` experience entry — the same terminal outcome as killing its gate. It is not a step skip: ADR 0185's "no admin override" concerns advancing a sequence past a live step, and still holds.

## Consequences
No migration. The scope-decision blind-approve edge an earlier draft of this ADR accepted is closed. Sessions/Features show the request as closed. Reversing a close is not offered.
