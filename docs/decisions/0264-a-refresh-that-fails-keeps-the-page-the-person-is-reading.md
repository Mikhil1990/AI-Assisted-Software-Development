# 0264. A refresh that fails keeps the page the person is reading

**Status:** Accepted
**Date:** 2026-10-12
**Stream:** `frontend-ux`
**Request:** none — owner-directed fix ([ADR 0209](0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md) §1 exception), found in a read-only front-end review on 2026-10-12
**Amends:** [ADR 0028](0028-migrations-run-once-per-process-not-per-connection.md) — its 20 s `request()` timeout stays the default.

## Problem

The request page re-reads itself every 3 s while the request is open. When one read fails (a
20 s browser timeout, a 5xx, a dropped connection), the page swaps the whole request for the
error screen. Nothing clears that error, so the person loses the screen they were reading until
they reload. The onboarding checklist polls every 2 s and has the same fault.

The read behind the request page is heavy: it binds every approval in the org to its request
one at a time, one to three queries each, on every poll.

Four buttons call a model inside the web request: the critical-field clarify note, the
document upload's shape review, the profile answer's enum match, and the cloud connector's
validate (remediation and escalation). The browser gives up at 20 s, which is the same as the
server's own model limit, so a slow but good answer is lost.

## Decision

1. **A failed refresh never removes loaded data.** The full-page error is only for the first
   load, when there is nothing to show. After data exists, a transient failure (no response,
   5xx, 408, 429) keeps the last data on screen and shows one quiet "Reconnecting…" line. The
   next good read clears it. A 401 (signed out) and a 404 (gone) still show their own states.
   One read runs at a time; after failures the poll backs off (3 s → 6 s → 10 s) and returns to
   its normal pace on the next success. A hidden tab does not poll; it reads once when shown.
2. **The request-page read binds approvals in batch.** The same binding rule, resolved with
   the existing set-based store reads instead of one lookup per approval. The response is
   byte-identical.
3. **The four model buttons carry a 45 s per-call browser limit.** `request()` takes an
   optional per-call timeout; every other call keeps 20 s. Each button shows a working state
   and stays usable for a retry. The server's fail-safe fallbacks are unchanged.

## Rejected

- **A new job type for the four buttons.** A seam change (K1) with a result store and a poll,
  for no gain: each model call is already bounded to 15–20 s on the server.
- **Raising the global 20 s.** It would let a hung read leave every page spinning longer — the
  failure ADR 0028 fixed.
- **A data library such as React Query.** A new dependency for two polls that need a few lines.

## Consequences

- A person may see data a few seconds old while "Reconnecting…" shows.
- Real production timing is not measured; the read's gain is measured on a seeded scratch
  database only.
- The cloud connector's validate can still wait longer than 45 s on the server (live cloud
  checks, then two sequential model passes, then a possible escalation publish). That route is
  recorded, not changed here.
