# Task 07 — Docs, map rows and the owner's demo

**Spec:** [phase-b/91](../spec-plan.md) · all VDs · contract row A12 · session D · no migration

## ⚠️ Before you start

- Confirm `tasks/06` is logged verified.
- Never hand-edit generated blocks. Never edit ADRs other than through a new one (ADR 0244 is already written).
- The demo waits on a deploy the owner asks for (K8).

## Steps

1. Map rows:
   - `map/01` F23/F24 (full read, skip check, docs folders, code search)
   - `map/03` (understand flow: fold, seams, `--fresh`; the U42 claim-check row's clone)
   - `map/04` (`product_seams` writer; `onboarding_state.steps.repo_docs.read_rules`/`ticked_paths`)
   - `map/05` (the understand route's `fresh`/`confirm` body; the consumers route's `unknown` swap)
2. `docs/architecture/workflows/01-repo-and-product-brain.md` rows 2.11 (roster now writes seams; fold) and 4.5
   (the click's full-write rule; Start fresh).
3. `docs/help/` Product page copy: Start fresh, the fold hint, "Add caller", and that the first run after this
   change asks for re-signing once. Run `scripts/render_help_docs.py --check`.
4. Check the dated notes pointing to ADR 0244 that the writer session added in specs 84/85/42 still match what was
   built; add a dated correction if not.
5. Owner demo, then the implementation-log entry and the Status line: `built` only when every criterion of
   `tasks/01`–`07` is verified, otherwise `partial` naming the open ones.

## Evaluation Criteria

1. `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Status edit (and the Stop hook's regen).
2. `grep -n "ADR 0159 §3" docs/constitution/product/map/*.md agent_core/cli/proddb.py` shows no line still saying
   understand-product writes no seams.
3. **(A12)** Owner demo on app.vyomgrid.com after a deploy the owner asks for, on personalAgent:
   - admin clicks Re-run understanding;
   - Repo docs → `folders/docs` has a summary and `.md` links, `folders/backend` lists `uv.lock` as skipped with a
     reason, deep android folders have pages;
   - Product → Connections shows POST /v1/ask, GET+POST /v1/events with "unknown consumers — human check";
   - the §03 card no longer flags `/v1/ask`, `personal-agent-vyomgrid` or doc paths, and still flags
     `GoogleWorkspaceProvider`;
   - a second Re-run opens no new sign-off card.
   Recorded as a row in request 05's *Checks and corrections* in the owner's words; the request is accepted only
   by the owner.
4. Whole suite: `uv run pytest` — passed count not below the session-A baseline; run by the owner if the owner has
   said tests run only at the end; record who ran it and the output line.
