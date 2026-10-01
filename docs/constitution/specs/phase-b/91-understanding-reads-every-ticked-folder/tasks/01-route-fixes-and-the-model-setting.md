# Task 01 — Routes carry their handler file, the matcher reads only route links, and the model thinks harder

**Spec:** [phase-b/91](../spec-plan.md) · VD1, VD2, VD12, VD13 · contract rows A1–A3 · session A · no migration

## ⚠️ Before you start

- Read the spec's Start here, VD1, VD2, VD12, VD13 and Review Notes 6, 10.
- Read the last two entries of `docs/status/direction-wedge.md` and `docs/status/phase-b-implementation-log.md`'s
  index; phase-b/84–86 code is on `main` (some uncommitted). Edit on top.
- `uv` PATH workaround if `~/.local/bin/uv` is broken:
  `export PATH=/home/mikhil-shetty/snap/code/current/.local/share/pipx/venvs/uv/bin:$PATH`.
- Use the codebase-memory graph first (`search_graph` with `limit`, `get_code_snippet`). Never run
  `index_repository` from the CLI (N2).
- The local customer checkouts at `../personalAgent` (commit `9ff7086`) and `../agentWhatsAppInterface`
  (`5044fee`) are the fixtures. Do not edit them.
- No new test (K7). No commit (K8). Do not re-open ADR 0244.

## Steps

1. `agent_core/context/codebase_map_project.py` route projection (`:296-307`): add VD1's fallback query for a
   Route with empty `file_path` (a `Function`/`Method` node with an edge into the Route, non-test, shortest path
   then alphabetical).
2. `agent_core/repo_docs.py` route links (`:415`): write `target_name` as `"<METHOD> <route>"`.
3. `agent_core/brain_claims.py::_route_links` (`:226-238`): drop the entry-points fallback; compare the path part
   of the link's `target_name` through `_route_key` (legacy no-method links still match); try the named
   connection first (VD2), else any; put the repo name in the found reason.
4. `config/local.json` + `config/config.example.json`: `repo_docs` and `brain_claims` → `reasoning_effort
   "high"`, `max_tokens 32000`. Model unchanged.
5. Reconcile the doc sections the `docs_sync` hook names (map/04 codebase-map contract row for `handler_file`).
6. Append the implementation-log entry (CLAUDE.md §2.3.1). B3 (VD13) is recorded as **waiting on the owner's
   deploy** unless the owner deploys during the session.

## Evaluation Criteria

1. **(A1)** Projecting a local cbm index of `../personalAgent` (index it through the MCP `index_repository` tool,
   not the CLI) gives ≥ 4 endpoints (`/health`, `/v1/ask`, GET+POST `/v1/events`) each with a non-empty
   `handler_file` under `backend/`, none under a test path. Command: a scratch script calling the projector and
   printing `[(e["method"], e["route"], e["handler_file"]) for e in endpoints]`; paste the output.
2. **(A2)** With a scratch DB holding a verified `route` link `POST /v1/events` on personalAgent and an
   entry-points line in agentWhatsAppInterface mentioning `/v1/events` with a `file` link, a route claim
   "WhatsApp channel calls POST /v1/events" is `found` with reason naming `personalAgent`, and its `links` contain
   no agentWhatsAppInterface `file` link. With the route link removed, the same claim is `not_found`.
3. **(A2)** A legacy route link `target_name = "/v1/ask"` (no method) still backs a claim `POST /v1/ask`.
4. **(A3)** `python3 -c "import json;c=json.load(open('config/config.example.json'))['llm']['agents'];print(c['repo_docs'],c['brain_claims'])"`
   prints both with `'reasoning_effort': 'high', 'max_tokens': 32000` and model `glm-5p3-flash`; same for
   `config/local.json`.
5. `uv run python -m py_compile agent_core/context/codebase_map_project.py agent_core/repo_docs.py agent_core/brain_claims.py` exits 0.
6. Targeted existing tests (end of session only, per the owner's rule): `uv run pytest tests/test_repo_docs_storable.py tests/test_brain_claims_leave_sections_alone.py -q` → all passed. Record the output line.
7. **(VD13)** Either recorded — hosted cbm version + `map_built.endpoints` for personalAgent after a Settings Re-read
  (from `uv run agent-cli proddb`), expected ≥ 4 — or the log names it "waiting on the owner's deploy".
