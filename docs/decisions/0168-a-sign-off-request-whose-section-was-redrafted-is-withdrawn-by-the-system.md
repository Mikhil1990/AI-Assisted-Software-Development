# 0168. A sign-off request whose section was redrafted is withdrawn by the system

**Status:** Accepted
**Date:** 2026-09-19
**Stream:** `frontend-ux`
**Narrows (one bullet only):** [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
— the rule that "nothing may quietly clear a decision" no longer covers a *pending*
`section_ratification` request whose section has since moved to a newer version. Every other part
of 0039 stands.
**Narrows:** [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
— a stale-on-arrival request is still refused if someone tries to approve it. It no longer also
waits in the queue for a human to find that out.
**Keeps:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only
humans ratify), [ADR 0007](0007-storage-backend-router.md) (both backends mirrored).

## Context

A `section_ratification` request records the section version it asks about (`patch_data.target_version`).
Approving it is refused once the section's `version` has moved (ADR 0047; `_approve_section_ratification`).
The Inbox card hides Approve in that case.

Nothing closes such a request. D3 (ADR 0039) handles a **signed** section that goes stale: it flags the
signature and opens a fresh request. It never looks at a request that is still **pending**. So each
redraft leaves the old request in the queue, where no one can approve it. A redraft happens on
re-understanding, on a notes redraft, and when U6 proposals feed back.

On the hosted app on 2026-09-19 (`agent-cli proddb`), all three open requests were in that state:
they were opened against v5, and their sections were at v7 and **already signed at v7**. The owner
saw Approve appear and then vanish on each one, and the "Waiting for sign-off" count included all three.

ADR 0039 names this case directly: a feature that closes a pending decision without a named human act
"requires one that supersedes it". This is that ADR, and it is limited to this one case.

## Decision

**When a section's version goes up, every pending `section_ratification` request for that section that
was opened against an older version is withdrawn by the system, in the same write as the version bump.**

1. **What is written.** The approval row is updated to `status='withdrawn'`, `decision='stale'`,
   `resolved_by=NULL` and `resolved_at=now`, with the reason
   `Out of date: section went from v<target> to v<new> after it was redrafted`. The approval row is the
   whole record; there is no separate log table. The system already closes a request with `withdrawn`
   and a `NULL` resolver when a superseding level-1 drops a persona (ADR 0100 §6) and when a plan is
   resubmitted (ADR 0152 §6), so this uses the same shape.
2. **Where it runs.** It runs inside `upsert_baseline_section`, the only place that bumps a section's
   version, and is mirrored in SQLite and Postgres. Every caller gets it: the ingest route, onboarding
   and re-index, notes redraft, and both derivers in `product_import`. Every query is scoped by
   `tenant_id`.
3. **Nothing is carried over.** The withdrawn request is not re-opened, re-queued or replaced. Someone
   asks again with *Ask for sign-off* or *Re-sign*. The request only asked whether version N was right,
   and nobody is waiting on version N any more.
4. **It is idempotent.** It only touches rows that are still `pending` with `target_version < new
   version`. A second bump, or two redrafts in a row, finds nothing new to close.

## What stays true

- **The system never signs or ratifies** (ADR 0035). Only a human approve writes `status='ratified'`.
  A withdrawal leaves the section's own row untouched.
- **A stale approve is still refused by the server** (ADR 0047). If a version bump lands between the
  page loading and the click, the approve is refused. The screen's version check stays as a safeguard.
- **D3 is unchanged.** It reads only `approved` rows, and it opens its fresh request at the *new*
  version, after the withdrawal has run. So a D3 request is never withdrawn by the bump that created it.
  A signed section that goes stale is still only flagged, never cleared (ADR 0039).
- **Every other pending decision** (dossier gates, level-1, cloud changes, plans, profile ratification)
  is still never closed without a named human act. Widening this rule needs another ADR.

## Consequences

- The Inbox's *Pending* tab and its counts drop the withdrawn request. It shows under *All* as
  *Out of date*, with the reason giving the two versions, and never as the wire value `stale`.
- On Product, the section goes back to *Ask for sign-off*, or *Re-sign* if it was signed before.
- D3 opens one fresh request per stale signature, at the version that first staled it. If the section
  is redrafted again before anyone signs, the next bump withdraws that request too, and D3 does not open
  another, because the signature is already flagged. The section then shows *Needs re-signing* with
  *Re-sign*. Before, that request would have stayed in the queue and could never be approved.
- Requests that were already dead before this change are not touched automatically. They are listed for
  a one-off cleanup that the owner applies.
- `approvals.decision` gains the value `stale`. It is written only by the system, and only together with
  `status='withdrawn'`.

## Alternatives rejected

- **Replace the dead request with a fresh one at the new version.** This was rejected by the owner on
  2026-09-19. It would queue a sign-off nobody asked for on every redraft, which is the queue growth
  ADR 0039 warns about.
- **Use `status='rejected'`.** This would read as a person sending the section back, which is a human
  decision the system did not make (ADR 0035).
- **Leave it to the screen only (hide dead requests).** The count on Home and in the Inbox, and every
  API caller, would still see them as waiting. The row itself has to say it is closed.
