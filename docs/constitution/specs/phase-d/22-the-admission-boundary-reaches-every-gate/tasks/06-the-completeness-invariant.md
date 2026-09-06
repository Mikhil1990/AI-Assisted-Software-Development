# Task 06 — the completeness table becomes an invariant, so an unwired consumer is a failing check rather than a discovery

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D13 · **Governing ADR:** [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7 · **Migration:** none · **Session:** B3 (with `05`)

## ⚠️ Before you start

- **`tasks/01`–`05` must all be built and their Evaluation Criteria verified.** This task asserts what
  they built; running it early produces an invariant that encodes the gap instead of closing it.
- Read ADR 0103 **§7** and the spec's **completeness table** — that table is what this task makes
  executable. Read **VD12**: three outputs are *outside* the packet model by decision, and the invariant
  must say so rather than treat them as missing.
- Read the spec's **Review Notes 6 and 9**.
- Read, in the source: `agent_monitoring/packet_types.py` in full — the `PacketTypeSpec` dataclass, its
  frozen-dispatch docstring, and `get_packet_type_spec`'s refusal.
- **K7 applies.** Do not add a new test module for this without asking the user first. The invariant
  below is deliberately shaped as **runtime data plus a deterministic check**, not as a test file; if
  you believe it belongs in the suite, raise it rather than adding one.
- **This task closes the unit.** It ends with the spec-plan Status flip and the rollup, and nothing
  else in this spec may be left unverified when it does.
- Record `uv run pytest` before your first edit.

## Steps

1. **Each packet type declares where it is wired.** `PacketTypeSpec` gains two fields: the dotted path
   of the **producer** call site and of the **consumer** call site — the function that writes the packet
   and the function that admits it. Filled in for all six from what `tasks/01`–`05` built. A type whose
   consumer is deliberately not a runtime call site (none, after this spec) would have to say so
   explicitly; there is no `None` that means "not done yet".
2. **One deterministic check resolves them.** A function in `agent_monitoring/packet_types.py` that,
   for every entry in `PACKET_TYPES`, imports and resolves both dotted paths and raises naming the type
   and the missing path if either does not resolve. Frozen-dispatch style, matching
   `get_packet_type_spec`'s existing shape: it raises, it does not warn. **A seventh type, or a renamed
   consumer, therefore fails loudly at the point it is added.**
3. **The out-of-model outputs are recorded, not silently absent.** The three VD12 rows — Product
   Understanding, Change Impact, Incident Learning → Code Correction — are written into the module's
   docstring with their reason and, for Incident Learning, the condition under which a seventh type
   would be argued (unit A2 exists). The docstring is where the next session looks; a decision that
   lives only in a spec is one indirection too far from the code it governs.
4. **`agent-cli doctor` reports it.** `cmd_doctor` — which D11 already gave a hosted-reachability probe
   — runs step 2's check and reports the wiring state per type, so an operator can see the boundary is
   whole without reading the source.
5. **The completeness table lands in the map.** `docs/constitution/product/map/03-runtime-flows.md`
   gains the six-row produce → sign → admit chain as a single table, and
   `map/05-surface-map.md` records which command is each type's producer and consumer. These are the
   rows a future change has to update, which is the point.
6. **Close the spec.** Reconcile every doc section the `docs_sync` hook names. Flip the spec-plan
   **Status** line to `built` with the date, the task/session breakdown and the final pytest count. Run
   `uv run python scripts/spec_status_rollup.py --write`. Append the one dated implementation-log entry
   for session B3 (§2.3.1's full contents), and name the stream in it.

## Evaluation Criteria

- **All six types resolve.** The step-2 check run against the built tree passes for all six, and its
  output lists each type with both resolved call sites. Show the full output.
- **It fails when it should.** Temporarily point one type's consumer path at a non-existent function:
  the check raises naming that type and that path. Restore it and show the check passing again. Show
  both runs.
- **There is no "not done yet" state.** `grep -n "None\|TODO\|not_wired\|unwired\|deferred" agent_monitoring/packet_types.py`
  shows no call-site field defaulting to a placeholder.
- **The three out-of-model outputs are named in the module docstring**, each with its reason, and
  Incident Learning with its A2 condition. Show the docstring.
- **`agent-cli doctor` reports the wiring.** Run it and show the per-type output alongside the existing
  hosted-reachability line.
- **The four D11 gaps are closed, demonstrated end to end.** One transcript showing, in order: a
  `plan --request` with no packet refusing (`feature_intent`); a build on a QA-ratified dossier refusing
  before opening its PR gate (`test_plan`); a `level-2` refusing another repo's hand-off
  (`repo_handoff`); an `infra-propose` refusing with no signed view (`deployment_view`). Four commands,
  four non-zero exits, four diagnostics. **This is the criterion the unit exists for.**
- **The map rows exist.** `grep -n "deployment_view\|repo_handoff\|test_plan" docs/constitution/product/map/03-runtime-flows.md`
  returns the new chain table.
- **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` → **1**.
- **No skip/force/offline flag anywhere in the tree.**
  `grep -rniE "no.?packet.?check|skip.?packet|skip.?admission|force.?packet|packet.?bypass"` over
  `agent_core/ agent_monitoring/ claude_plugin/ cloud_deployment/ scripts/` → no matches.
- **`scripts/spec_status_rollup.py --check`** exits 0 after the Status flip.
- **`claude plugin validate claude_plugin --strict`** → passes, exit 0.
- **`uv run pytest`** at or above the recorded baseline, exit 0. Report both counts.
