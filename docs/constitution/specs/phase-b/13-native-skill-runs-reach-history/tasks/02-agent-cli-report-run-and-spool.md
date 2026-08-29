# Task 02: `agent-cli report-run` + Local Spool

**Spec:** [Native Skill Runs Reach Run History](../spec-plan.md) — Implementation Plan steps 7–13
**Depends on:** task 01 (`POST /api/runs` must exist to post to and to test against).
**Stream:** `agent-context`
**Decisions:** all closed — VD4 (env-var credential, no `agent-cli login`), VD5 (fail-open + spool + replay). [ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) §2–§3.

---

## ⚠️ Before you start — address these first

1. **Record the test baseline:** `uv run pytest` (should be ≥ 126 + task 01's tests).
2. **Confirm the new tests with the user (K7).**
3. **Fail-open is the whole point.** Review Note 3. The **only** non-zero exit from `agent-cli report-run` is an argument/usage error. A rejected PAT, an unreachable host, a `500`, a timeout — all append to the spool and exit `0`. If a skill step sees a non-zero exit here, the developer's `change-impact` run looks broken.
4. **No new runtime dependency.** `agent-cli` today has no `requests`/`httpx` in its runtime deps for this. Use `urllib.request` from the stdlib (the VS Code client uses Node's global `fetch` for the same reason — deliberately dependency-free). If the repo already ships `httpx` as a non-dev dep, using it is fine — check `pyproject.toml` first and say which you chose.
5. **Do not touch `agent_monitoring/`.** This task is `agent_core/` only.
6. **The spool path is `~/.agent-platform/spool/runs.jsonl`** — expand `~` via `Path.home()`, create parents. One JSON object per line (append-only). Never rewrite the whole file after a partial flush (Review Note 4).

---

## Steps

1. **`agent_core/hosted_client.py`** (new). One function:
   `post_run(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> str` — POSTs `body` as JSON to `{api_url}/api/runs` with `Authorization: Bearer {pat}`, returns the `run_id` on `201`, raises a typed `HostedClientError` (with the parsed `{"detail": ...}` message when present) on anything else. No retry inside this function — the spool is the retry mechanism.

2. **`agent-cli report-run` subcommand** (`agent_core/cli.py`, new `cmd_report_run` + parser). Arguments:
   - `--action` (required), `--repo` (required), `--pr` (int, default `0`)
   - `--status` (required: `succeeded` | `failed` | `pending_approval`)
   - `--started-at` (ISO 8601, required), `--completed-at` (ISO 8601, default: now)
   - `--report-file` (optional path — its contents become `report`)
   - `--error` (optional string)
   - `--context-file` (optional path to the `agent-cli context` / `plan-context` JSON — parsed and sent as `context_snapshot`)
   - `--repo-path` (optional, default `.`) — only used to default `--repo` to the checkout's directory name if `--repo` is omitted; do **not** resolve an identity from it.

3. **Credential resolution.** `api_url = os.environ.get("AGENT_PLATFORM_API_URL")`, `pat = os.environ.get("AGENT_PLATFORM_PAT")`. Both present → attempt the post. Either missing → skip the post, go straight to spool, **no warning** (the developer has not opted in).

4. **Flush first.** At the start of `cmd_report_run` (only when credentials are present): read the spool file line by line; for each record oldest-first, `post_run(...)`; on `201` drop that line; on the first `HostedClientError` **stop** and keep that line and all after it. Rewrite the file with exactly the un-sent remainder (write to a temp file, `os.replace`). Print a one-line summary (`flushed N spooled run(s); M still pending`).

5. **Post this run.** Build `body` from the arguments. If credentials present and the flush did not already fail: `run_id = post_run(body, ...)`; print `AGENT_PLATFORM_RUN_ID:{run_id}` to stdout (mirrors `instrumentation.RUN_ID_MARKER_PREFIX` so the skill can cite it) and exit `0`.

6. **Spool on failure.** If the post raised, or credentials were missing: append `body` (as one JSON line) to the spool. If `AGENT_PLATFORM_PAT` was set, print a warning to **stderr**: `run not reported (<reason>); spooled to ~/.agent-platform/spool/runs.jsonl, will retry on the next agent-cli report-run`. Exit `0`.

7. **Spool cap.** Before appending, if the spool exceeds a cap (500 lines or 5 MB, whichever first), drop the oldest lines to fit and note it in the warning. Add `agent-cli report-run --flush-only` (attempt a flush, post nothing) for manual recovery, and document clearing the spool (`rm ~/.agent-platform/spool/runs.jsonl`) in `runbook.md`.

8. **Tests** (`tests/agent_core/test_report_run.py`, new), K7-confirmed. Use a stub HTTP server (`http.server` in a thread) or monkeypatch `hosted_client.post_run`:
   - creds set, server returns `201` → run posted, `AGENT_PLATFORM_RUN_ID:` on stdout, exit `0`, spool empty.
   - creds set, server returns `503` → spool has one line matching the body, stderr warns, exit `0`.
   - creds **unset** → spool has the line, **no** stderr warning, exit `0`.
   - spool pre-seeded with 3 lines, server `201`s all → spool empty, then this run posted.
   - spool pre-seeded with 3 lines, server `201`s the 1st and `500`s the 2nd → spool has lines 2 and 3 (+ this run, since the flush failed), exit `0`.
   - `--context-file` pointing at a real `agent-cli context` output → `context_snapshot` in the posted body.
   - bad `--status` → non-zero exit (the one allowed failure).

9. **Map / docs.** `docs/constitution/product/map/02-module-graph.md`: add the `agent_core.hosted_client → hosted API (POST /api/runs)` edge. `docs/constitution/product/map/05-public-surfaces.md`: add the `agent-cli report-run` command. `docs/architecture/07-deployment-view.md` and its env-var inventory: add `AGENT_PLATFORM_API_URL` and `AGENT_PLATFORM_PAT` (optional; unset ⇒ native runs spool locally and do not reach the backend).

---

## Evaluation Criteria

- [ ] `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` set, server up → `agent-cli report-run --action change-impact --repo x --status succeeded --started-at <ts>` posts the run and prints `AGENT_PLATFORM_RUN_ID:<uuid>`
- [ ] Server down (or `PAT` invalid) → same command exits `0`, `~/.agent-platform/spool/runs.jsonl` gains a line, stderr warns
- [ ] `AGENT_PLATFORM_PAT` unset → command exits `0`, spools, **no** stderr warning
- [ ] With N records spooled and the server up, the next `report-run` posts all N (oldest-first) then this one; a mid-flush `500` leaves the un-sent tail in the file (byte-compared)
- [ ] `--context-file` contents arrive as `context_snapshot` (asserted against the stub's received body)
- [ ] Bad `--status` → non-zero exit; every network/auth failure → exit `0`
- [ ] `grep -rn 'requests\|httpx' agent_core/hosted_client.py` — matches only if `pyproject.toml` already ships it as a runtime dep; otherwise stdlib only
- [ ] `uv run pytest` passes at ≥ (task 01's count) + the new tests
- [ ] `map/02-module-graph.md`, `map/05-public-surfaces.md`, `docs/architecture/07-deployment-view.md` updated

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` per spec-plan §2.3.1: steps by number, criteria + signal, test count before/after, files touched, where task 03 starts.
- Reconcile every doc section the `docs_sync` hook names.
- `runbook.md`: the two env vars and how to clear the spool.
