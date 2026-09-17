# Task 04 — Remove the company mode and the per-repo execution mode

**Spec:** [phase-d/30](../spec-plan.md) · **ADR:** [0149](../../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) § Consequences *Removed*
**Session:** C. **Migration:** **one** — the only one in this spec. **New tests:** none unless asked.

---

## ⚠️ Before you start

- Read ADR 0149 § Consequences and VD10, Review Note 6. Read the audit's §3.1 (every `deployment_model`
  hit, classified) in `deployment-model-workflow-audit-report.md`.
- Run and paste into the log the starting counts:
  `grep -rln "deployment_model\|execution_mode\|local_onboard_command\|awaiting_runtime\|report_over_http\|ALLOWED_DEPLOYMENT_MODELS" agent_core agent_monitoring cloud_deployment claude_plugin vscode_extension/src --include=*.py --include=*.ts --include=*.tsx --include=*.md | grep -v migrations`.
- **The next migration number is whatever follows the highest file in
  `agent_monitoring/migrations/versions/` at session start** (`0056_product_questions.py` at synthesis time).
- Keep `runs.deployment_model` (history) and ADR 0107's `"native"` literal (VD10).
- `onboard-repo`'s DB-direct (hosted) path is the one that survives; the `report_over_http` path is
  deleted, not merged into it.

## Steps

1. **Migration** `<next>_drop_execution_switches`: drop `org_runtime_config.deployment_model` (and its
   CHECK) and `repo_connections.execution_mode`. SQLite uses batch mode, following the nearest prior
   column-dropping migration's pattern. `downgrade` re-adds both with their old defaults (`B`, `local`).
2. **Server:** remove the fields from `TenantConfig` (`agent_core/models/tenant.py`), `ALLOWED_DEPLOYMENT_MODELS`,
   the runtime-config read/write and the Settings field validation, ADR 0147 §2's write in
   `api_create_repo`, `execution_mode` from repo create/list/serialize on both backends,
   `local_onboard_command`, the `awaiting_runtime` state, `history.py`/`instrumentation.py` mode stamping
   (runs no longer get a mode label beyond `"native"` where ADR 0107 sets it).
3. **Onboarding:** delete the `report_over_http` branches in `agent_core/cli/onboard.py` and the
   `onboarding_interview` `deployment_model` field and `prompts/onboarding_interview/skills/cloud.md`'s
   "always ask" line.
4. **Webhook:** delete the `deployment_model == "A"` skip in `cloud_deployment/agent_serverless/adapters/azure_functions.py:92`.
5. **SPA / extension:** remove the Settings runtime row (`RuntimeConfigSection.tsx`), the connect
   form's hosted/local choice (`ConnectRepoForm.tsx`), the types and copy entries; `vscode_extension/src/types.ts`.
6. **Skills:** remove any `local-onboard` instruction that hands out an onboard command; say onboarding
   runs in the app.
7. **Docs:** `docs/help/onboarding.md`, `architecture/07` (the ADR 0149 pointer note becomes the
   current statement), `map/04` data-contract rows for both columns, `map/05` runtime-config and repo
   routes, `unit-catalog.md` R19's "until this lands" sentence stays until the spec's Status flips.

## Evaluation Criteria

1. `uv run alembic upgrade head` then `downgrade -1` then `upgrade head` on a scratch SQLite copy:
   all three exit `0`; `PRAGMA table_info(org_runtime_config)` and `(repo_connections)` after the final
   upgrade show neither column (print them). Same upgrade against Postgres if a local one is available;
   if not, say so in the log.
2. The starting grep from Before-you-start, re-run → only lines under `migrations/` or the literal
   `"native"` / `runs` history column remain; paste the output.
3. `cd agent_monitoring/frontend && npm run build` (or the repo's configured type check) exits `0`.
4. `cd vscode_extension && npm run compile` exits `0`.
5. `POST /api/orgs/{org}/repos` with no `execution_mode` field → `201`; with a stale client still
   sending `execution_mode` → also `201` and the field is dropped (`RepoConnectionCreateRequest` has no
   `model_config`, so pydantic ignores extras — an old SPA tab keeps working). Print both responses.
6. `azure_functions.py` handler invoked with a stub tenant → reaches the analysis enqueue (no early return).
7. `claude plugin validate --strict` exits `0`.
8. `uv run pytest` count recorded; updated tests named.
