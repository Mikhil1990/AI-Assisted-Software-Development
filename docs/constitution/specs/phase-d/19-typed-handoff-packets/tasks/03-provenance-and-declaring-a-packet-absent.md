# Task 03 — the provenance triple, and declaring a required packet absent

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §4 · **Migration:** none

## ⚠️ Before you start

- **Session B1 (`tasks/01`+`02`) must be done first**, with its criteria verified.
- Read ADR 0099 §4's first paragraph and the spec's **Review Note 1**. The decision this task encodes
  is that **`absent` is a value, not a missing row** — "the customer declined this step and produced
  nothing" is information the system must be able to state.
- Read [ADR 0031](../../../../../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
  §*the org connection is the unit* — this task is the mechanical half of the modular boundary we sell.
- Record `uv run pytest` before your first edit.

## Steps

1. **`producer` gets its meaning.** `agent` — one of our agents wrote it, `produced_by` names the agent
   key. `customer_upload` — a human at the customer uploaded it, `produced_by` names the user id.
   `absent` — a required packet the customer has declined to produce; `produced_by` is `NULL`,
   `payload_json` is an empty object, and a `reason` field in the payload records why.
2. **A route to declare a packet absent:** `POST /api/packets/absent` taking type, subject and a
   **mandatory** reason. It creates a row with `producer='absent'`, `status='signed'` (a human declared
   it; the declaration itself is the signature) and records who declared it.
   **A blank reason is a `400`** — an unexplained absence is the thing this route exists to prevent.
3. **A declared-absent packet is a legitimate resolution, not a failure.** Nothing may treat it as an
   error, and the run it belongs to is not marked failed. It makes the feature **yellow** (`tasks/04`)
   and nothing else.
4. **Publishing the shape.** When a packet is required and not yet produced, the API must be able to
   hand back "here is what we need from you" — the declared shape from `tasks/02` plus the persona who
   owes it and their assignment. Add `GET /api/dossiers/{id}/required-packets` returning, per required
   type: the shape, the owing persona, the assignee, and the current packet (or `null`).
5. **SPA.** The dossier's packet inspector shows the provenance of each packet with a distinct
   treatment for `absent`, and offers the declare-absent action with its mandatory reason.
6. **Docs.** `map/06-public-surfaces.md` gains the two routes. `docs/help/onboarding.md` gains a short
   section on what a customer does when they decline to run a step — this is customer-facing behaviour
   and it is the first time we have any.

## Evaluation Criteria

- The three `producer` values are distinguishable in a query: a test seeds one of each and asserts
  three different results from `list_packets`, and asserts that "no row" is a **fourth**, distinct
  outcome from `producer='absent'`.
- `POST /api/packets/absent` with an empty or whitespace-only reason returns `400`; with a reason it
  returns a row whose `producer` is `absent`, `payload_json` carries the reason, and `signed_by` is the
  caller.
- Declaring a packet absent does **not** fail any run: seed a run, declare its required packet absent,
  and assert the run's status is unchanged. Show the before/after status.
- `GET /api/dossiers/{id}/required-packets` returns, for a dossier with a ratified persona set, one
  entry per required type carrying a non-empty shape and the owing persona. (Before `tasks/06` lands,
  the required set is the full six — say so in the test rather than pretending otherwise.)
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The yellow computation itself (`tasks/04`). The persona-set computation (`tasks/05`). Upload
(`tasks/07`). Refusing to run when a packet is absent — that is unit **D11**, and it is specifically
**not** what absent means here.

## Close the loop

Part of session **B2** with `tasks/04` — one dated entry covering both.
