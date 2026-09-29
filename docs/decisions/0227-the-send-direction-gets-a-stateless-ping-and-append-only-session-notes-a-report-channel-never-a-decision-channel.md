# 0227. The send direction gets a stateless ping and append-only session notes — a report channel, never a decision channel

**Status:** Accepted — owner brief 2026-09-29 (code lane).
**Date:** 2026-09-29
**Builds on:** [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(a token never decides), [ADR 0191](0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)
(the internal credential is GET-only on a whitelist), [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(the one existing local → web-app write).

## Context

The local → web-app leg is weak two ways, both seen the week of 2026-09-25. A new machine cannot prove
its token's *write* path (or which org it is bound to) before the first real job, because the only write
(`POST /api/runs`) needs finished work to report. And a local session is invisible mid-run: one derailed
for a whole session and the request page showed nothing, because the only send channel fires once, at the end.

## Decisions

1. **`POST /api/ping` is a stateless auth + org echo.** It returns `{org_id, org_name, user_email,
   auth_source}` from the resolved `Identity`, writes nothing, and exists so setup can end with "you are
   talking to org **X** as **Y**". Cookie or PAT; a cookie caller passes the CSRF check like any write.
   The internal credential is refused by construction (a POST is never on its GET-only allow-list).
2. **Notes are a report channel, never a decision channel.** `POST`/`GET /api/dossiers/{id}/notes` are
   writable by any org member (PAT or cookie) and display-only: no gate, approval, packet signature or
   sign-off step reads a note, and the decision routes stay `require_cookie_decider`. `kind`
   (`progress`/`blocker`/`note`) is presentation only.
3. **Append-only in v1.** No edit, no delete; a correction is a new note. The table is `dossier_notes`
   (migration `0067`, both stores behind the `db.py` seam). Notes ride the existing
   `GET /api/dossiers/{id}` read as `session_notes` (oldest first) so the request page's existing 3 s
   poll carries them — no new poller, socket or SSE event.
4. **Org scope comes from the credential only.** Every store call is filtered by `identity.org_id`;
   author, org and `auth_source` are stamped server-side, never body fields. A dossier of another org
   is a 404, indistinguishable from a missing one.

## Rejected

Editable/deletable notes (breaks the audit story); a note kind that could carry a decision (blurs ADR 0151);
a dedicated notes stream (the page already polls).
