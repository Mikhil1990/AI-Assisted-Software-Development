# Task 03 — The panel shows chosen and skipped pages; help, docs and map reconciled

**Spec:** [phase-b/96](../spec-plan.md) · VD12, VD13 · session C · no migration · SPA and docs only

## ⚠️ Before you start

- `tasks/02` must be logged done with every criterion verified. Reuse its scratch DB, which holds a `feature_spec`
  packet whose `context_manifest.repo_docs` row has VD12's fields.
- Read the spec's VD12, VD13 and Review Note 1.
- Read `agent_monitoring/frontend/src/pages/Dossier.tsx:282-374` and `types.ts:724-736` before editing.
- No change under `agent_core/` or to any route. No new test (K7). No commit (K8).

## Steps

1. `types.ts` `ContextManifestRow`: optional `chosen?: {key: string; reason: string}[]`, `skipped?: string[]`,
   `gone?: string[]`, `ignored_asks?: string[]`, `toc_chars?: number`, `pick_calls?: number`, `plan_calls?: number`.
2. `Dossier.tsx`: for the `repo_docs` row, keep the existing line, and when `chosen` is present add two folded
   `<details>` lists: summary "Chosen (N)" — one item per key with VD12's reason words; summary "Not chosen (M)" —
   keys only. When `gone` is non-empty, one line "No longer in the repo docs: <keys>". When `pass_chars` > 0, the
   line ends "; P characters of chosen pages read in a separate pass" for `repo_docs`. Words, not colour alone. A
   packet without `chosen` (older runs) renders exactly as today.
3. Docs:
   - `docs/help/local-setup-and-integration-qa.md:151`: replace "the same repo docs the hosted Design step reads" with
     a sentence saying `plan-context` gives the repo docs under the old size limit, while the hosted runs read the
     pages chosen for the request and list them on the request page. Then `uv run python scripts/render_help_docs.py`.
   - `docs/architecture/blocks/feature-planning.md:22-35`: the choose → read whole → fetch once → save flow; the
     pass only for a surplus (ADR 0261).
   - `docs/architecture/workflows/02-persona-work-cycle.md` step 6: one sentence on the choice and the panel.
4. map/05 `:26` (`plan-context`: unchanged by ADR 0261, says why) and map/01 (the panel row, if any).
5. Owner demo, only after a deploy the owner asks for: the next real feature request shows the lists on its request
   page. Do not deploy.
6. Append the implementation-log entry. When criteria 1–6 hold and the owner has seen criterion 7, flip the spec's
   Status line per the log; otherwise keep it `partial` and say what is left.

## Evaluation Criteria

1. `cd agent_monitoring/frontend && npx tsc --noEmit && npm run build` — both exit 0.
2. **Browser, local stack** (real `uvicorn` on the scratch DB, Playwright or a screenshot): the Analysis stage of
   `baa206d2` shows "What this run read" with "Chosen (22)" and "Not chosen (19)"; opening "Chosen" shows
   `Mikhil1990/personalAgent:overview — always read` and `Mikhil1990/agentWhatsAppInterface:contracts — linked from a
   chosen page`.
3. **Old packets.** A packet whose `repo_docs` row has no `chosen` shows the same text as on `HEAD` (compare the
   rendered row text for one seeded old packet before and after).
4. `uv run python scripts/render_help_docs.py --check` exits 0, and
   `grep -c "same repo docs the hosted Design step reads" docs/help/local-setup-and-integration-qa.md` is 0.
5. `grep -n "_read_overflow\|20,000" docs/architecture/blocks/feature-planning.md` shows only lines that say the
   pass is for a surplus.
6. `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Stop hook.
7. **Owner demo (open until the owner's deploy):** the owner opens the next real feature request and sees the chosen
   and not-chosen lists, and judges whether a needed page was skipped (ADR 0261 Consequences).

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` (stream `agent-context`).
- map/01 and map/05 rows updated; help re-rendered.
