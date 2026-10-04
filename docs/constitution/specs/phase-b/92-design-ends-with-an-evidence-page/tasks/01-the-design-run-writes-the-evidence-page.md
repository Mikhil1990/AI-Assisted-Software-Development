# Task 01 — The Design run writes the evidence page into the `feature_spec` packet

**Spec:** [phase-b/92](../spec-plan.md) · VD1–VD8 · session A · no migration

## ⚠️ Before you start

- Read the spec's Start here, VD1–VD8, *What stays unchanged* and Review Notes 1–6.
- Read the last two entries of `docs/status/direction-wedge.md` and the entry index of
  `docs/status/phase-b-implementation-log.md`.
- Read [ADR 0252](../../../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §1. Do not re-open it.
- `uv` PATH workaround if `~/.local/bin/uv` is broken:
  `export PATH=/home/mikhil-shetty/snap/code/current/.local/share/pipx/venvs/uv/bin:$PATH`.
- Use the codebase-memory graph first (`search_graph` with `limit`, `get_code_snippet`). Never run
  `index_repository` from the CLI (N2).
- The Design prompt and `_parse_plan_output` must not change (Review Note 4). No new test (K7). No commit (K8).

## Steps

1. Create `agent_core/prompts/evidence_page/system.md` and `user.md` (`prompt_version: 1`), loaded as
   `agent_core/prompts/close_proposals/` is loaded. The user template has slots for the spec plan, the task file
   and one chunk of sources; each source is headed `[brain §NN]` or `[repo_docs <page_key>]`. It asks for the JSON
   list of VD3.
2. Add `draft_evidence_page(client, spec_markdown, task_file, bundle) -> dict` in a new module
   `agent_core/evidence_page.py` (a new file: no existing module owns a post-Design step, and
   `feature_planning.py` must stay unchanged):
   - build the source list (VD2 order);
   - pack it into ≤ 20,000-character calls (reuse the chunk size constant from `run_inputs.py`; split only an
     item that alone exceeds it, at line boundaries);
   - call the model per chunk through the `LLMClient` protocol with agent key `feature_planning`;
   - apply VD3's verbatim rule and de-duplication, and number the items `E1…En`;
   - return VD4's shape. Any raise → VD5's `failed` shape.
3. In `agent_core/cli/plan_build.py`'s design branch (`:584-629`), after a Format B result parses and before the
   payload is built, call `draft_evidence_page` and set `payload["evidence"]`. Nothing on the `full` or
   `analysis` path, nor on a Format A result.
4. Add the `evidence` row to the run's `context_manifest` (VD7) and print one job-output line:
   `evidence: <status>, <n> items, <calls> calls`.
5. `agent_monitoring/api/_helpers.py`: add `DESIGN_TIMEOUT_SECONDS = 3600` next to `UNDERSTAND_TIMEOUT_SECONDS`
   (`:840`) and use it where the Design job is queued (`:5775`). Print the Design call's seconds and the evidence
   step's seconds in the job output (VD10).
6. Add `"evidence"` to `feature_spec.optional_fields` in `agent_monitoring/packet_types.py:98-101`.
7. Reconcile the doc sections the `docs_sync` hook names: map/04 (`feature_spec` payload row) and map/03 (the
   Design run flow).
8. Append the implementation-log entry (CLAUDE.md §2.3.1).

## Evaluation Criteria

1. **Written.** A scratch script runs the design branch with a stub client that returns a valid JSON list. The
   bundle has 3 brain sections and 2 repo-docs pages. The stored payload has `evidence.status == "written"`,
   items with ids `E1…`, each `check == "not checked against code"`. Paste the printed payload's `evidence`.
2. **Never cut (Review Note 1).** With sources totalling ≥ 45,000 characters (one page alone 25,000), the stub
   records ≥ 3 calls. Every `ref` appears in at least one call's input. The 25,000-character page arrives as 2
   consecutive parts. Paste the call count and the per-call ref lists.
3. **Only Design Format B.** The same stub on a Format A Design reply, on `--phase analysis` and on `full` makes 0
   evidence calls. No payload holds an `evidence` key. Paste the three call counts.
4. **Analysis unchanged.** The Analysis payload's key set is identical before and after the change on the same
   stub input (print `sorted(payload)` both times).
5. **Design call unchanged (Review Note 4).** `git diff agent_core/agents/feature_planning.py` is empty.
6. **No server route changes.** `git diff agent_monitoring/api/` shows only the `DESIGN_TIMEOUT_SECONDS` lines in
   `_helpers.py`; `git diff --stat` does not list `agent_monitoring/plan_submissions.py` or `_app.py`.
7. **Verbatim (Review Note 2).** A stub reply with one exact quote and one paraphrase keeps exactly 1 item.
8. **Fail-open (Review Note 3).** A stub that raises on the second call gives `status: "failed"`, `items: []`, an
   `error` naming call 2, and the plan is still submitted. Paste the job output line.
9. `uv run python -m py_compile agent_core/evidence_page.py agent_core/cli/plan_build.py agent_monitoring/packet_types.py`
   exits 0.
10. Targeted existing tests, end of session: run `grep -rl "plan_build\|packet_types\|feature_planning" tests`
    and then `uv run pytest <those files> -q`. All pass; record the output line.
11. **Run time (VD10, Review Note 8).** `grep -n "DESIGN_TIMEOUT_SECONDS" agent_monitoring/api/_helpers.py` shows the
    constant (3600) and its use at the Design enqueue. The stub run's output prints `design: <s> s` and
    `evidence: <status>, <n> items, <calls> calls, <s> s`.

## Close the loop

- One diary entry in `docs/status/phase-b-implementation-log.md` (not the stream ledger), naming stream
  `agent-context`.
- map/03 and map/04 rows updated in this session.
- Do not flip the spec Status (session B does).
