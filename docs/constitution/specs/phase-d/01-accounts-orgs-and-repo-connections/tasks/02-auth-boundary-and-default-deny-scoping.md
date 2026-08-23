# Task 02: Auth Boundary & Default-Deny Scoping

**Spec:** [Accounts, Organizations & Repo Connections](../spec-plan.md) — Implementation Plan steps 3–5
**Depends on:** Task 01, and Decisions 1, 2 and 5 answered

---

## Steps

1. Add an authenticated-identity dependency at the `agent_monitoring/api.py` boundary using the
   provider chosen in Decision 1. In hosted mode an unauthenticated `/api/*` request returns
   401; in local mode it resolves to the default org (Decision 5).
2. Apply org scoping **where the query is built**, in `db_sqlite.py`/`db_postgres.py`, not in
   each route handler. A query with no org filter must return nothing rather than everything.
3. Thread the resolved org through every existing route: `/api/runs`, `/api/runs/{id}`,
   `/api/runs/{id}/context`, `/api/stats`, `/api/jobs*`, `/api/approvals*`, and the
   server-rendered `/`, `/runs/{id}`, `/approvals` pages.
4. Return permission-denied distinguishably from not-found, so
   [04](../../04-workspace-shell-and-navigation/spec-plan.md) can render the right state.
5. Add the org, member, invite, and repo-connection routes from the spec's API Contract.
6. Confirm `agent-cli` still runs end-to-end with no login and no server.

---

## Evaluation Criteria

- [ ] A caller in org A requesting org B's run **by id** gets nothing — not a redacted row
- [ ] Every `/api/*` route rejects an unauthenticated caller in hosted mode
- [ ] Removing a route's scope argument makes it return empty, not another org's data
- [ ] `agent-cli impact` on a local checkout works with no login
- [ ] `uv run pytest` passes
