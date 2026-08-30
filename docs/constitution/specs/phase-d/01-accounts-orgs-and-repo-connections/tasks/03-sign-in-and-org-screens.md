# Task 03: Sign-In, Org, Repo & Token Screens

**Spec:** [Accounts, Organizations & Repo Connections](../spec-plan.md) — Implementation Plan steps 9–10
**Depends on:** Task 02. All decisions answered — D3 (auto personal org on first sign-in), D6 (no roles, so no role UI), D9/[ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) (cookie session; PATs minted from Settings), [ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) (four-location shell; **no per-persona rendering**)

---

## ⚠️ Before you start — address these first

**1. Do not read [product/dashboard-spec.md](../../../../../archive/product/dashboard-spec.md) as a
specification.** It is **superseded** ([ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md))
and it is the most detailed screen inventory in the repo, which makes it the most likely thing to
be followed by accident. Two of its ideas must **not** reach the code:

- its **§ Per-persona view specification** ("must show / must not show" per persona), and
- its **design principle 2** — *"A Business Stakeholder and a Developer looking at the same run
  must not see the same page."*

There is no role to branch on (D6). Every user in an org sees the same shell. If you find yourself
writing a conditional on who the user *is*, stop.

**2. The SPA holds no credential.** The session is an HttpOnly cookie the JavaScript cannot read
([ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)).
Do not add a token to `localStorage`, to a header, or to app state. Requests are same-origin
fetches with credentials included, plus a CSRF token on state-changing calls.

**3. There is no org-creation screen.** First sign-in already created a personal org (D3). Building
a "create your organization" step re-opens a decision that was closed — renaming, inviting and
creating additional orgs live in Settings only.

**4. Confirm Task 02's routes respond before writing UI against them.** Signed-out and
permission-denied are *distinct server responses* (Task 02 step 8); if the API is collapsing them,
fix it there — this task must render them as distinct states, which it cannot do over an API that
does not distinguish them.

**5. Do not add tests unless asked.** Run the existing suite.

---

## Steps

1. Add sign-in and the `GET /api/me` bootstrap call to `agent_monitoring/frontend/src/api.ts`;
   every page waits on the resolved identity before rendering. The SPA holds **no token** — the
   session is an HttpOnly cookie, so requests are plain same-origin fetches with credentials
   included (D9). Attach the CSRF token on state-changing calls.
2. **No org-creation screen.** First sign-in already landed the user in a personal org (D3); the
   SPA's job is to render it, and to offer renaming/inviting/creating-another only in Settings.
3. Add Settings screens for the org — **members, invites, connected repos, and API tokens** —
   placed under the Settings location defined in
   [04](../../04-workspace-shell-and-navigation/spec-plan.md), not as a new top-level page. The
   token screen mints (showing the plaintext exactly once, with a copy affordance and an explicit
   "you will not see this again"), lists by prefix, and revokes.
4. **Render the same shell for everyone.** [ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
   retires per-persona rendering; `dashboard-spec.md`'s § Per-persona view "must show / must not
   show" rules are superseded and must **not** be implemented. There is no role to branch on (D6).
5. Update `components/Nav.tsx` to show the signed-in identity and the current org.
6. Handle the signed-out and permission-denied states explicitly; neither may render as a generic
   error or an empty list. They are distinct server responses (Task 02 step 8) — render them as
   distinct states.
7. **The extension's credential is a PAT minted here** — the extension pastes it into VS Code
   `SecretStorage` ([ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)).
   That closes what step 7 of the old plan deferred to [07](../../07-vscode-surface-parity/spec-plan.md);
   what remains open in 07 is only the *acquisition ergonomics* (paste vs. device code vs. VS Code's
   auth provider API), which does not block this task.
8. If [04](../../04-workspace-shell-and-navigation/spec-plan.md) Decision 1 kept the server-rendered
   pages, apply the same sign-in gate to `/`, `/runs/{id}` and `/approvals`.

---

## Evaluation Criteria

- [ ] A new user signs in, lands in a personal org, and connects a repo without a terminal and
      without an org-creation step
- [ ] An invited teammate signs in and sees the same pending approvals
- [ ] Signed-out and permission-denied render as distinct, explained states
- [ ] Every user in an org sees the same shell — no persona- or role-conditional rendering anywhere
- [ ] The SPA holds no credential in JavaScript and makes no unscoped API call
- [ ] A PAT minted in Settings authenticates the VS Code extension; revoking it in Settings stops it
- [ ] `uv run pytest` passes
