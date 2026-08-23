# Task 03: Sign-In, Org & Repo Screens

**Spec:** [Accounts, Organizations & Repo Connections](../spec-plan.md) — Implementation Plan steps 6–7
**Depends on:** Task 02

---

## Steps

1. Add sign-in and the `GET /api/me` bootstrap call to `agent_monitoring/frontend/src/api.ts`;
   every page waits on the resolved identity before rendering.
2. Add Settings screens for the org: members, invites, and connected repos — placed under the
   Settings location defined in [04](../../04-workspace-shell-and-navigation/spec-plan.md), not
   as a new top-level page.
3. Update `components/Nav.tsx` to show the signed-in identity and the current org.
4. Handle the signed-out and permission-denied states explicitly; neither may render as a
   generic error or an empty list.
5. Issue a session token the VS Code extension can reuse
   ([07](../../07-vscode-surface-parity/spec-plan.md) Decision 1 determines its form).
6. If Decision 1 in [04](../../04-workspace-shell-and-navigation/spec-plan.md) kept the
   server-rendered pages, apply the same sign-in gate to `/`, `/runs/{id}` and `/approvals`.

---

## Evaluation Criteria

- [ ] A new user signs in, lands in an org, and connects a repo without a terminal
- [ ] An invited teammate signs in and sees the same pending approvals
- [ ] Signed-out and permission-denied render as distinct, explained states
- [ ] The SPA makes no unscoped API call
- [ ] `uv run pytest` passes
