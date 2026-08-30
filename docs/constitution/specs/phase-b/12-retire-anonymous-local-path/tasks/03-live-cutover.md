# Task 03: Live Cutover of app.vyomgrid.com

**Spec:** [Retire the Anonymous Local Auth Path](../spec-plan.md) — Implementation Plan steps 10–12
**Depends on:** Task 01 (code) **and** Task 02 (Auth0 production application + config wiring).
**Stream:** `deployment`
**Decisions:** VD6 (P1 owns the cutover), VD7 / [ADR 0043](../../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md).

---

## ⚠️ Before you start

1. **This is an outward-facing production change** — it changes how a live site behaves for anyone
   who reaches it. Confirm timing with the user before deploying. There is a window during the deploy
   where the site is unavailable.
2. **`hosted` behaviour fails safe.** Since task 01, the app refuses to boot without OIDC config. If
   the App Service settings are wrong, the deploy fails and the previous revision keeps serving — it
   cannot silently fall back to no-auth. Use that: set the config, confirm it, *then* deploy the
   build.
3. **Have a rollback plan.** The previous container revision (with `AGENT_MONITORING_AUTH_MODE=local`)
   is the rollback. Know how to swap back before you start.
4. **Existing data — decided (VD8).** `app.vyomgrid.com` has been running in `local` mode, so all
   existing runs / jobs / approvals carry `tenant_id="local"`. **This task backfills them to the
   `vyomgrid-prod` org**: a one-off assignment of the `orgs.id="local"` rows to the real production
   org id so the history stays visible in the connected-org view. Not orphaned, not deleted. Do the
   backfill as part of the cutover and record row counts in the status entry.

---

## Steps

10. **Cut over the deployment.**
    - Set on the Azure App Service: `AGENT_MONITORING_OIDC_ISSUER`, `AGENT_MONITORING_OIDC_CLIENT_ID`
      (plain settings), `AGENT_MONITORING_OIDC_CLIENT_SECRET`, `AGENT_MONITORING_SESSION_SECRET`
      (Key Vault references). Use the **production** Auth0 application from task 02.
    - **Remove `AGENT_MONITORING_AUTH_MODE=local`** from `infra/dashboard/main.bicep` and from the
      live App Service settings.
    - Deploy the task-01 build.
    - Confirm the process booted (it will not, if config is incomplete — that is the safety net).

10b. **Backfill `tenant_id="local"` history (VD8).** Once signed in and the real `vyomgrid-prod` org
    id is known, run a one-off `UPDATE` reassigning the `orgs.id="local"` runs / jobs / approvals
    rows to that org id. Capture per-table row counts for the status entry. Leave the `orgs.id="local"`
    seed row itself in place (harmless once the `local` branch is gone).

11. **Verify production.**
    - Anonymous `curl -s -o /dev/null -w '%{http_code}' https://app.vyomgrid.com/api/runs` → `401`.
    - Browser: visiting `https://app.vyomgrid.com/app` with no session renders the sign-in screen.
    - Sign in through Auth0 → land in a personal org, no org-creation step (phase-d/01 D3).
    - In Settings, mint a PAT. Configure the VS Code extension with it → the approval inbox and
      in-flight runs load (VD4 — verifying, not changing, the extension).
    - `curl` with `Authorization: Bearer <that PAT>` against `https://app.vyomgrid.com/api/runs` →
      `200`.

12. **Reconcile.**
    - `runbook.md`: replace the P1 "defect" note with the shipped state; add the operator heads-up
      that this stack now requires OIDC config to boot.
    - `docs/architecture/07-deployment-view.md`: Auth0 in the deployment topology; the App Service
      settings list; remove `AGENT_MONITORING_AUTH_MODE=local`.
    - `docs/architecture/02-constraints.md`: the "Authentication is hosted-only" row loses its "code
      does not match this yet" caveat; the "Multi-tenant with no roles yet" row loses the `local`
      default description.
    - `docs/status/connectors.md`, `docs/status/backend-ui.md`, `docs/status/not-built.md`: reconcile.
    - Auto-memory `project_vyomgrid_dashboard_deployment`: update with the Auth0 dependency and the
      new boot requirement.
    - `docs/vision/open-questions.md` #9: note ADR 0032's item 1 is now shipped.

---

## Evaluation Criteria

- [ ] `curl https://app.vyomgrid.com/api/runs` with no credential → `401`
- [ ] `https://app.vyomgrid.com/app` renders the sign-in screen to an anonymous visitor
- [ ] A real Auth0 sign-in on production lands in a personal org with no extra step
- [ ] A production-minted PAT authenticates both `curl` and the VS Code extension
- [ ] `infra/dashboard/main.bicep` contains no `AGENT_MONITORING_AUTH_MODE`
- [ ] The App Service has no `AGENT_MONITORING_AUTH_MODE=local` setting
- [ ] A deliberately incomplete config causes a **failed deploy**, not an unauthenticated site (verify in a staging slot if available, else reason about it from `load_auth_config`)
- [ ] `runbook.md` and `docs/architecture/07-deployment-view.md` reflect the shipped state
- [ ] `tenant_id="local"` rows backfilled to the `vyomgrid-prod` org (VD8); per-table row counts in the status entry

---

## Close the loop

- Dated entry in `docs/status/phase-b-implementation-log.md` — this is the spec's last task, so also
  flip the spec's **Status** line to *built <date>* and update `docs/constitution/specs/README.md`.
- **One diary only** ([ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)):
  the implementation-log entry above is it. Do **not** also append to `docs/status/deployment.md`.
  Write `docs/status/direction-wedge.md` only if this cutover changed direction — retiring the
  anonymous path already has its wedge line; shipping it is a build event, not a direction change.
- Reconcile every section the `docs_sync` hook names.
