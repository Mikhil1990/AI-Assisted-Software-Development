# Task 01 — the ratified required set becomes readable, and `admit-packet` can admit all of it at once

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D13 · **Governing ADR:** [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §1 · **Migration:** none · **Session:** B1 (with `02`)

## ⚠️ Before you start

- Units **D10** ([phase-d/19](../../19-typed-handoff-packets/spec-plan.md)) and **D11**
  ([phase-d/20](../../20-mandatory-packet-inputs/spec-plan.md)) must both be `built`. This task adds a
  mode to a command D11 shipped; there is nothing to add it to otherwise.
- Read ADR 0103 **§1** (one call per dossier, and why not a loop in skill prose) and **§2** (why
  `--dossier-id` is optional). Read ADR 0100 **§5** (a persona outside the ratified set owes no packet)
  and **§3** (an empty ratified set is legal and is the dependency-bump path).
- Read the spec's **Review Notes 3, 6 and 11** — all three are about this task.
- Read, in the source: `agent_monitoring/api/_app.py:4223` (`api_dossier_required_packets`, including
  the `required_set_source` string it currently returns); `agent_monitoring/api/_helpers.py:1091`
  (`dossier_required_personas`) and `:1055` (`RATIFIED_PERSONA_APPROVAL_GATE`);
  `agent_monitoring/packet_types.py`; `agent_core/hosted_client.py::get_packet` (the shape a new read
  follows); `agent_core/cli/native.py::cmd_admit_packet`; `agent_core/packet_admission.py` in full.
- **The single-type door is not being replaced.** `--packet-id --expected-type` keeps its exact current
  behaviour and its exact current output. This task adds a mode beside it.
- **`require_admitted_packet` is not being modified.** If this task edits that function's validation
  logic, something has gone wrong — the new mode loops around it.
- Record `uv run pytest` before your first edit. D11 closed at **653 passed, 12 skipped**.

## Steps

1. **Map the ratified persona set to the packet types it owes.** One mapping, in
   `agent_monitoring/`, from a ratified persona key to the packet type that persona produces, derived
   from `packet_types.PACKET_TYPES[*].producer_persona_or_agent` rather than hand-listed — a seventh
   type or a renamed persona must not require editing a second list. `feature_spec` is produced by
   `feature_planning` (an agent, not a persona slot) and is therefore **not** in this mapping; it stays
   unconditional (Review Note 5).
2. **Narrow `GET /api/dossiers/{id}/required-packets` to the ratified set.** Replace the `"full-six
   (pre-D10 tasks/06 …)"` behaviour and its self-describing string. The response distinguishes three
   states explicitly, in a field a caller can branch on:
   - **no ratified set** — level 1 has not been approved (`dossier_required_personas(...)["ratified"]
     is None`);
   - **empty ratified set** — level 1 approved with no personas required;
   - **a set** — the types those personas owe, each with its shape, owing persona, that persona's
     assignee, and the current packet or `null`, exactly as the route already returns them.
   `yellow` stays in the response, computed fresh, gating nothing (Review Note 11 — this route is a
   read; it grows no refusal).
3. **A runtime read for it.** `agent_core/hosted_client.py` gains one function following `get_packet`'s
   shape exactly (same auth, same timeout convention, same `HostedClientError` on transport failure) that
   fetches this route for a dossier.
4. **`agent-cli admit-packet --dossier-id <id>`.** A second, mutually exclusive mode beside
   `--packet-id --expected-type`. It fetches the required set, then for each type in it calls the
   **existing** `require_admitted_packet` with that type and that type's current packet id, in a stable
   order. Behaviour:
   - **no ratified set** ⇒ refuse, non-zero, with a diagnostic saying level 1 has not decided what this
     feature requires and naming the level-1 gate as the way through;
   - **empty ratified set** ⇒ admit nothing, exit **0**, print that the ratified set is empty;
   - **any type failing** ⇒ refuse on the **first** failure with ADR 0101 §4's unmodified four-part
     diagnostic for that type, and do not continue;
   - **a required type with no packet at all** ⇒ the `missing` refusal mode, not a skip;
   - **all admitted** ⇒ exit 0, one confirmation line per type, noting any that was a human-declared
     `absent` (that feature reads yellow — ADR 0099 §4, never a refusal).
   Passing both `--dossier-id` and `--packet-id` is a usage error, exit non-zero, before any I/O.
5. **No second validation.** The new mode contains no type check, no signature check, no org check and
   no addressee check of its own. It resolves ids and calls the one function.
6. **Docs.** `map/05-surface-map.md` — the `admit-packet` row gains the `--dossier-id` mode; the
   required-packets route row records the narrowed return and the three states. `map/04-data-contracts.md`
   — the required-packets response contract. `map/02-module-graph.md` — `hosted_client`'s new read and
   `agent_core/cli/native.py`'s new consumer of it.

## Evaluation Criteria

- **The route returns the ratified set, and the stale string is gone.** `grep -rn "full-six" agent_monitoring/`
  → **no matches**. Against a seeded dossier whose ratified set is exactly `["qa_test_owner"]`, the route
  returns exactly one entry, `test_plan`. Show the request and the JSON.
- **Three states, three different answers.** Three seeded dossiers — level 1 unapproved, level 1
  approved with an empty set, level 1 approved with `["ux_designer","qa_test_owner"]` — produce a route
  response whose state field differs in all three, and `agent-cli admit-packet --dossier-id` against
  them exits **non-zero / 0 / (depends on packets)** respectively. Show all three exit codes side by
  side. **Review Note 3 — collapsing the first two is the failure this criterion exists to catch.**
- **Refusal on the first failing type, with the diagnostic unchanged.** A dossier ratifying two personas
  where the first type's packet is unsigned: exit non-zero, the four-part diagnostic names **that**
  type, and the second type is never fetched. Show the output and assert the second fetch did not
  happen.
- **A required type with no packet refuses as `missing`**, and is not silently skipped. Show the exit
  code and the reason.
- **A human-declared `absent` packet in the required set passes**, exit 0, with the yellow note — and
  goes through a visibly different branch from "no packet" (ADR 0101 §2 / D11 Review Note 2). Assert
  both in one run.
- **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` → **1**.
  `grep -rniE "status.*==.*.signed.|expected_type|repo_connection_ids" agent_core/cli/native.py` shows
  no re-implemented validation in the new mode.
- **Mode exclusivity.** `agent-cli admit-packet --dossier-id X --packet-id Y --expected-type feature_spec`
  exits non-zero with a usage error and makes **no** HTTP call (assert with the client stubbed to raise
  if called).
- **Unreachable still fails closed.** `--dossier-id` with `AGENT_PLATFORM_API_URL` unset exits non-zero
  with the `unreachable` reason. **Review Note 1 of phase-d/20 applies unchanged to the new mode.**
- **No refusal in the route.** `grep -n "HTTPException" agent_monitoring/api/_app.py` around
  `api_dossier_required_packets` shows only the pre-existing 404-for-missing-dossier, no new gate
  (Review Note 11).
- **`uv run pytest`** at or above the recorded baseline, exit 0. Report both counts.
