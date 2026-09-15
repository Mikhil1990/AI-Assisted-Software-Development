# U3 · tasks/04 — When understanding runs: first read, all read, new repo, a click — never a push

**Session D.** Stream `agent-context`. No migration.

## ⚠️ Before you start

- Read ADR 0141 §2–§3, phase-d/28 VD2 (the derivation position being moved), the spec's VD2, VD12, VD13 and
  Review Note 4.
- **Closed:** a push re-reads the code map only. A manual Re-read of one repo does not re-run understanding.
  Adding a repo after all were read reads only that repo. There is no automatic re-understanding on any
  schedule.
- Read before editing: `agent_core/cli/onboard.py::cmd_onboard_repo` (its DB-direct branch end, where
  `derive_product_sections_from_inputs` is called), `agent_core/cli/jobs.py::cmd_reindex_push`,
  `agent_monitoring/api.py::enqueue_reindex_job` and the manual re-read route, the `RepoOnboarder` step that
  writes `map_built`. `trace_path("cmd_onboard_repo", mode="calls")` first.

## Steps

1. `enqueue_reindex_job(..., trigger)`: the webhook fan-out passes `webhook`, Settings Re-read passes
   `reread`, the connect/first setup passes nothing (derived per VD12). The job args carry `--trigger`.
2. `cmd_onboard_repo --trigger`: implement VD12 exactly. The existing end-of-command derivation moves behind
   the trigger check; `derive_product_sections_from_inputs` is called from one helper
   `run_understanding(conn, org_id, product_id, moment, repo_id?)` which runs the pass(es) from tasks/03,
   stores proposals/questions, derives, and sets `last_understood_at`. The D11 credential hard-fail moves with it.
3. `new_repo` detection: a connection whose first successful read happens while `last_understood_at` is
   already non-null for the product.
4. New `agent-cli understand-product --product-id` (cross-repo pass + derivation, no read) — wire the tasks/03
   `POST …/understand` route to enqueue it (replace the 501).
5. VD13 folder report in the `map_built` step (deterministic, from the checkout).
6. Journey payload: add `last_understood_at` and `code_changed_since_understood` (any connection's
   `last_reindexed_at > last_understood_at`).
7. Reconcile: `map/03` runtime flows (onboard trigger branches, understand-product), `map/05` (new CLI command),
   `docs/status/backend-ui.md` if it describes push behaviour, the phase-d/28 spec is **not** edited (its
   Status is `built`; ADR 0141 records the amendment).

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Push never reaches understanding | run `agent-cli onboard-repo … --trigger webhook` on a read fixture with a stub/recording `LLMClient` → 0 LLM calls, `last_understood_at` unchanged, `onboarding_state.last_reindexed_at` advanced (printed before/after) |
| 2 | Push path carries the trigger end to end | `cmd_reindex_push` with a fake push payload → the enqueued job's args contain `--trigger webhook` (job row JSON) |
| 3 | Re-read is read-only too | `--trigger reread` → 0 LLM calls |
| 4 | First reads + all-read | two-repo fixture, stub client: first repo read → one repo pass, no derivation; second → repo pass + cross-repo pass + derivation, `last_understood_at` set (call log) |
| 5 | New repo reads only itself | third repo added after (4) → its repo pass + fit pass + derivation; repos 1–2 `last_reindexed_at` unchanged |
| 6 | Click re-runs without reading | `POST …/understand` as admin → job → cross-repo pass + derivation, no connection's `last_reindexed_at` changes; member → 403 |
| 7 | Folder report | `onboarding_state.steps.map_built.folders` on this repo: ≤ 200 entries, no `node_modules`/`.git`/`dist` paths (jq output) |
| 8 | Banner input | after (1), journey payload `code_changed_since_understood: true` |
| 9 | Suite | `uv run pytest` count ≥ baseline (list updated onboarding tests), no new tests |
