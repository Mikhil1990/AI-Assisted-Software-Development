# Task 03 — Measure the first live runs; the owner walks the scenario

**Spec:** [phase-b/98](../spec-plan.md) · VD7 · session C · no migration · no code unless a measure says so

## ⚠️ Before you start

- tasks/02's criteria are all met and logged; **phase-b/97 is built** (tasks/01 and tasks/02).
- The owner has deployed this code and run `/release-pair` for 0.7.5 (K8). Do not deploy or release.
- Read the spec's VD7 and request 11's Walk now. Read prod only through the operator tools
  (`agent-cli logdigest`, `scripts/proddb.py`); never write to prod.

## Steps

1. With the owner, raise one real request on app.vyomgrid.com whose intake, Analysis and Design runs ask
   questions (one change of a flow of 3+ steps, so diagrams are due).
2. Run `uv run --with azure-monitor-query agent-cli logdigest --provider azure --workspace-id <id> --window 2h --all --out /tmp/logdigest.jsonl`;
   read the `llm_call` lines of each run: agent key, completion tokens, `max_tokens`. If the digest says
   App Insights was not read, stop and tell the owner.
3. From `scripts/proddb.py`, read that request's question approvals' `patch_data` (counts only, no row
   copied into the repo): how many options carry `flow`, how many questions carry none.
4. Walk (1)–(5) with the owner (below); record each result and any correction in request 11's
   *Checks and corrections* table in the owner's words.
5. Append the implementation-log entry; flip this spec's Status to `built` only when both criteria hold.

## Evaluation Criteria

1. **(A16)** For each `llm_call` line of the first intake, Analysis and Design runs that wrote diagrams:
   completion tokens < `max_tokens`, and none failed at the ceiling. Each run's numbers are written in the
   log. A run above 80 % of its ceiling is reported to the owner (VD7) — the ceiling is not changed here.
2. **(A17)** The owner, on app.vyomgrid.com, on that request's page: (1) opens a gate with 3 questions and
   sees each option's diagram change as they move; (2) opens a question with no diagram — one column;
   (3) opens a spec-decision question with options, a recommendation, diagrams and the "Why this blocks
   the build" line; (4) opens a sign-off in the same panel; (5) repeats (1) on a phone. The owner accepts
   it in their own words — recorded in request 11's statements and *Checks and corrections*. Only then may
   request 11 close.
