# Task 01: Normalized `Ticket` and Provider Client

**Spec:** [Ticketing Intake](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** **Decision 1 (which provider) must be answered first — everything blocks on it**

---

## Steps

1. Create `agent_core/models/ticket.py` with the `Ticket` model from the spec's
   **Data Contract** section. `provider` and `raw` exist for write-back routing and debugging
   only — agent code reads neither.
2. Create `agent_core/integrations/<provider>.py` with a client exposing
   `get_ticket(key_or_url: str) -> Ticket`. Follow `github_api.py` for HTTP, error, and
   retry conventions.
3. Map that provider's acceptance-criteria representation (checklist / custom field / markdown
   section) into `Ticket.acceptance_criteria: List[str]`. This normalization is the adapter's
   job, never the planner's.
4. Resolve credentials **only** through `SecretResolver.resolve(name, env_var=..., tenant_env=...)`.
   Write no new credential-handling code.
5. Add a fixture of one real (anonymized) ticket payload for offline testing.

---

## Evaluation Criteria

- [ ] `Ticket` carries no provider-specific field outside `provider` and `raw`
- [ ] A real ticket id/URL round-trips into a populated `Ticket`
- [ ] Acceptance criteria normalize to a list for the chosen provider
- [ ] No credential is read from anywhere but `SecretResolver`
- [ ] Exactly **one** provider exists in `agent_core/integrations/` after this task
