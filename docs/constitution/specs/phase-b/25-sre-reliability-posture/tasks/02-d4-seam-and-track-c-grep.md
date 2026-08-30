# R10 · tasks/02 — the D4 §11 seam doc + the consolidated Track C read-only proof

## ⚠️ Before you start

- `tasks/01` merged: `SREAgent`, `sre_digest`, `agent-cli sre-digest`, the Activity digest.
- Read: unit **D4** in `docs/roadmap/unit-catalog.md`; `docs/vision/product-vision.md` §6.4;
  `docs/decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md`.
- This task is docs + one consolidation test. No new runtime behaviour. Record `uv run pytest`
  baseline.

## Steps

1. **D4 seam doc** — in `docs/architecture/blocks/sre.md` (and a pointer from the R10 spec):
   the SRE digest's `## Risks` section is the release-readiness content D4's SRE/Ops sign-off
   ratifies as §11 Risks. State what D4 must do to consume it (read the latest
   `audit_reports` `kind="reliability"` row for the repo/org; attach it to the §11 section
   version; the sign-off records `ratified_against_version`). R10 does not build any of that.
2. **`docs/roadmap/unit-catalog.md`** — the D4 entry gains a line: "Consumes R10's
   `kind="reliability"` digest as the §11 sign-off input." (The R10/Track C prose is reconciled by
   the close-out step of this Mode A session, but confirm it here.)
3. **Consolidated read-only test** — extend `tests/agent_core/test_cloud_query_readonly.py` (or a
   sibling) to scan the **entire Track C surface** in one place:
   `agent_core/cloud_ops/`, `agent_core/integrations/{azure,aws,gcp}_resource_query.py`,
   `agent_core/integrations/pipeline_query*.py`, `agent_core/agents/{infrastructure,devops,sre}.py`,
   `agent_core/sre_digest.py` — for the mutation/trigger regex, asserting the only occurrences are
   inside `ChangeProposal.commands` list literals or prompt strings, never a call.
4. **map/03** — ensure the four Track C flows (infra Q&A, infra propose, pipeline read/re-run,
   pipeline author, SRE digest) are present and marked built; remove the "Track C … unbuilt" hedge
   left from the ADR 0057 era.
5. Append the phase-b implementation-log + `docs/status/deployment.md` entries; flip the R10 spec
   Status line to `built`.

## Evaluation Criteria

1. `docs/architecture/blocks/sre.md` documents the D4 §11 consumption seam and states R10 builds no
   sign-off object.
2. `docs/roadmap/unit-catalog.md` D4 entry names the `kind="reliability"` digest as its §11 input.
3. The consolidated test passes and **fails** when a mutating verb is injected into any one of the
   listed Track C files (verify with `agent_core/agents/devops.py`, then revert).
4. `grep -rn "Track C.*unbuilt\|Role B.*unbuilt" docs/constitution/product/map/` → no match.
5. `uv run pytest` → baseline unchanged apart from the consolidated test · `uv run python
   scripts/spec_status_rollup.py --check` → exit 0 · `claude plugin validate --strict` → exit 0.

## Not verified (state plainly)

- D4 itself — unbuilt. This task documents the seam only.
- Any Track C capability against a real cloud / CI account — no customer credential across R6–R10.
