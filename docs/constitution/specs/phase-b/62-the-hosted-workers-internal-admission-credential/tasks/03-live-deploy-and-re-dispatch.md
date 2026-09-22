# Task 03 — Live deploy, a real signed-packet round trip, and re-dispatch

**Spec:** [phase-b/62](../spec-plan.md) · **ADR:** [0191](../../../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)
**Session:** 2 — **not started**, a separate session from `tasks/01`+`02`.
**Migration:** none (the one migration is in `tasks/01`). **New tests:** none unless the user asks.

---

## ⚠️ Before you start

- Confirm `tasks/01` and `tasks/02` are recorded verified in `docs/status/deployment.md`'s dated
  entry before starting — if either is not, stop and say so.
- Provision `INTERNAL_CREDENTIAL_ENCRYPTION_KEY` as an App Service app setting sourced from Key
  Vault `vyomgriddashboardkv` (the same channel `github-app-private-key` and the SMTP password
  already use, ADR 0191 §2) — this is a live-infrastructure change and needs the owner's
  confirmation before it is made, not assumed.
- This is the session that deploys a production image and touches real cloud state — treat every
  step as ask-first, not autopilot, per CLAUDE.md's guardrails on actions with a wide blast radius.

## Steps (outline only — detailed at session-2 start, once `tasks/01`+`02` are confirmed live)

1. Provision the encryption-key app setting; confirm it resolves via `default_resolver()` in the
   deployed environment (not just locally).
2. Deploy the image carrying `tasks/01`+`02`'s changes to the production App Service.
3. Verify a real org's internal credential mints on first dispatch (or at org creation, for any org
   created after deploy) — read it back from the production DB via `agent-cli proddb` (read-only),
   never written to from here.
4. Re-dispatch the four originally-failed jobs (`aafb6edd`, `51706d31`, `ee11e3cc`, `3ddde520`) via
   fresh `POST /api/jobs` calls carrying their original `argv` — re-approving scope will not retry
   them (hand-offs are cut once); confirm each now clears packet admission and proceeds.
5. Confirm the SMS-collector request (dossier `12eac025`) resumes at its live business-stakeholder
   step.
6. Flip this task's line in the spec's Status to `built`, and append the closing dated entry to
   `docs/status/deployment.md`.

**This file is a placeholder for session-2 planning — it is not executed by this spec's session 1
and carries no Evaluation Criteria until that session opens and settles the live-deploy specifics.**
