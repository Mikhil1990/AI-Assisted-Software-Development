# Task 04 — yellow, computed from provenance, stored nowhere, enforcing nothing

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §4 · **Migration:** none

## ⚠️ Before you start

- **`tasks/03` must be done first**, with its criteria verified.
- Read ADR 0099 §4 in full, and
  [ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
  in full. Read the spec's **Review Notes 2 and 3** — they are both about this task, and they describe
  the two ways an implementation that passes its tests can still be wrong.
- Read `agent_monitoring/benchmark.py`. **That is the shape to copy**: derived from real signals, never
  authored, no stored score, no LLM in the path.
- Record `uv run pytest` before your first edit.

## Steps

1. **One pure function**, `compute_yellow(conn, org_id, subject)`, returning a structured result: a
   boolean, and the list of reasons — each naming the packet type, the persona who owes it, and which
   condition fired. A feature is yellow when any packet in its required set is `absent`, is unsigned,
   or is `customer_upload` whose shape review returned `thin` or `missing_fields`.
2. **It reads; it never writes.** No column, no cache, no memo table. Adding one is the failure mode
   this task is written to prevent.
3. **It propagates by walking, not by stamping.** A downstream artifact is yellow when any input in its
   derivation chain is yellow — computed by walking the input set at read time. A release view showing
   yellow re-walks; it does not read a flag someone set.
4. **It never gates.** No caller returns non-zero, raises, refuses, or short-circuits on the strength of
   a yellow result. It is rendered and it is carried in API responses. That is the whole of its job.
5. **Surface it** on `GET /api/dossiers/{id}`, on the run detail response, and in the SPA — a label with
   its reasons on hover, on the dossier and on anything derived from it.
6. **Docs.** `map/03-runtime-flows.md` gains the derivation; `docs/status/backend-ui.md` gains a dated
   line saying what yellow means and, explicitly, that it blocks nothing.

## Evaluation Criteria

- `grep -rn "is_yellow\|yellow_flag\|yellow_at" agent_monitoring/ agent_core/ --include=*.py` finds **no
  stored field** — matches only in the computation and its callers. Show the grep and its output.
- Inspecting both backends' schemas for any column whose name contains `yellow` returns nothing. Show
  the query.
- A feature with one `absent` packet computes yellow with exactly one reason naming that type and its
  persona; supplying and signing that packet makes the **same** call compute not-yellow with **no**
  write in between. Assert no write: wrap the connection and count `INSERT`/`UPDATE` statements — the
  count is zero.
- A downstream artifact derived from a yellow input computes yellow; making the input not-yellow makes
  the downstream computation not-yellow on the next read, again with no write.
- **No caller gates on it.** Every call site of `compute_yellow` is enumerated in the test, and each is
  asserted to be a render or a response field — none raises, returns non-zero, or branches to a refusal.
  Show the enumeration.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The shape-review verdict that feeds one of the three conditions (`tasks/07` — until then that condition
is unreachable and the test says so). The persona-set computation that defines "required" (`tasks/05`).
Anything that refuses work — unit **D11**, and even there, never on yellow.

## Close the loop

Part of session **B2** with `tasks/03` — **one** dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files, their Steps and both sets of
criteria with real signals. `map/03` and `map/06` updated. Name where session **B3** starts.
