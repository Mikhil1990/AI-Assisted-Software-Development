# Task 01: Normalized `Ticket` and ADO Boards Client

**Spec:** [Ticketing Intake](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** Nothing — Verified Decision D1 (provider = ADO Boards) is closed; this is the
first task

---

## ⚠️ Before you start

D1–D6 are closed (see the spec's **Verified Decisions**). This task builds the ADO Boards client
only — Jira and Linear are explicitly out of scope until ADO is proven end to end (spec Success
Criteria item 4). Do not build a provider-abstraction layer for the other two; add them only when
a later spec picks them up.

---

## Steps

1. Create `agent_core/models/ticket.py` with the `Ticket` model from the spec's
   **Data Contract** section. `provider` and `raw` exist for write-back routing and debugging
   only — agent code reads neither.
2. Create `agent_core/integrations/ado_boards.py` with a client exposing
   `get_ticket(key_or_url: str) -> Ticket`. Follow `github_api.py` for HTTP, error, and
   retry conventions.
3. Map ADO Boards' acceptance-criteria representation (its "Acceptance Criteria" custom field on
   the work item) into `Ticket.acceptance_criteria: List[str]`. This normalization is the
   adapter's job, never the planner's.
4. Resolve credentials **only** through `SecretResolver.resolve(name, env_var=..., tenant_env=...)`.
   Write no new credential-handling code.
5. Add a fixture of one real (anonymized) ADO work-item payload for offline testing.

---

## Evaluation Criteria

- [ ] `Ticket` carries no provider-specific field outside `provider` and `raw`
- [ ] A real ADO work-item id/URL round-trips into a populated `Ticket`
- [ ] Acceptance criteria normalize to a list from ADO's custom field
- [ ] No credential is read from anywhere but `SecretResolver`
- [ ] Exactly **one** provider (`ado_boards.py`) exists in `agent_core/integrations/` after this
      task
