# Task 02 — the six packet types, their declared shapes, and the hosted routes

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 · **Migration:** none

## ⚠️ Before you start

- **`tasks/01` must be done first**, and its criteria verified.
- Read ADR 0099 §3's producer/consumer table. **The six types are settled — this task transcribes them,
  it does not choose them.** There is no `security`, go-live/ORR or marketing/CS type, and adding one
  is a decision change, not a convenience.
- Read `agent_monitoring/api/_app.py`'s dossier routes for the route shape and the `Identity`/org
  scoping every route here must follow.
- Record `uv run pytest` before your first edit.

## Steps

1. **One registry module** — a frozen mapping from type name to its declared shape: required fields,
   optional fields, the producing agent key or persona, the consuming agent, and the `subject_type` it
   attaches to. Frozen dispatch in the Track C adapter style: an unknown type is a `ValueError` naming
   the six legal values, never a silent pass-through.
2. **The declared shape is the contract the shape review reads** (`tasks/07`) and the thing we publish
   to a customer who is producing the document themselves. It must be serialisable as JSON, because
   that is how it is published.
3. **Routes**, all org-scoped: `POST /api/packets` (create a `draft`),
   `GET /api/packets/{id}`, `GET /api/packets?subject_type=&subject_id=&type=` (list),
   `POST /api/packets/{id}/sign` (records `signed_by`/`signed_at`/`signed_against`),
   `GET /api/packet-types` and `GET /api/packet-types/{type}` (the published shape).
4. **Signing is a human action, always.** `POST /api/packets/{id}/sign` records the caller's identity;
   there is no service path to it and no agent key may reach it
   ([ADR 0035](../../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)).
5. **`repo_handoff` keeps its own route.** `GET /api/dossiers/{id}/handoffs/{connection_id}` stays
   exactly as D8 built it; the generic routes are additive.
6. **SPA.** A packet inspector on the dossier page listing this dossier's packets with type, version,
   producer, signer and status. Read-only in this task.
7. **Docs.** `map/06-public-surfaces.md` gains the new routes; `map/04-data-contracts.md` gains the six
   declared shapes.

## Evaluation Criteria

- `GET /api/packet-types` returns exactly six types, and their names match ADR 0099 §3's table
  character for character. A test asserts the set equality, not a subset.
- Creating a packet of an unregistered type returns `400` and the error names the six legal values.
  `grep` the codebase for a fallback branch that accepts an unknown type — there must be none.
- Every route rejects a caller from another org with `404` (not `403` — matching the existing dossier
  routes' behaviour; check and match whatever they actually do, and say which).
- `POST /api/packets/{id}/sign` sets `signed_by` to the calling identity, and a request with no
  identity is rejected. No code path sets `signed_by` from an agent key: assert by `grep` that
  `sign_packet` has exactly one caller and it is the route.
- A packet created and signed round-trips through the SPA inspector — take the actual JSON the page
  fetches and show it carries type, version, producer, signer and status.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Provenance semantics (`tasks/03`), yellow (`tasks/04`), the persona-set computation (`tasks/05`–`06`),
upload and shape review (`tasks/07`). Any agent actually *requiring* a packet — unit **D11**.

## Close the loop

Part of session **B1** with `tasks/01` — **one** dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files, their Steps and both sets of
criteria with real signals ([ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
`map/04` and `map/06` updated. Name where `tasks/03` starts.
