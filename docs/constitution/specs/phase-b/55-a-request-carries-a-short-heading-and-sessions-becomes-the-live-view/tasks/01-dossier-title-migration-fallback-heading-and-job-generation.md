# Task 01 — Migration `0062_dossier_title`, the fallback heading at intake, and the job's fail-open heading pass

**Spec:** [phase-b/55](../spec-plan.md) · **Session:** one session, two grouped tasks — this is task 01
**Governing ADR:** [0183](../../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
**Depends on:** nothing.

## ⚠️ Before you start

- This session's **one migration** is `0062_dossier_title`. No second migration may land in this
  session (CLAUDE.md §2) — that is why run-report persistence was rejected (ADR 0183 § Rejected).
- Read ADR 0183 in full and spec 55's §Verified Decisions (VD1–VD5). A closed decision is not a
  choice (CLAUDE.md §2.3.6): the kind always wins, no "PR:" prefix, no editing, no backfill.
- The LLM call belongs in the **job**, never the API route (ADR 0015). The pass is clone-free
  (ADR 0176 §2) and resolves config worker-side (`load_config(Path.cwd(), agent="<key>")` — the
  `product_import.py:783/921/939` pattern; the phase-b/54 bugs fixed in commit `ce77bd0` are the
  precedent for why `repo_root` handling matters even on a repo-less pass).
- **Test baseline:** record it before your first edit — `.venv/bin/python -m pytest` (baseline
  **689 passed, 12 skipped**; `uv` is broken here — dangling symlink; use the venv directly). The
  spec expects the baseline plus your new-work delta at close-out; report real counts.
- **No new tests unless the user asks (K7)**; do run the existing suite. Do not commit or push (K8).
  Work lands on `main`, no branch (N18).
- Verification recipe for task 02's browser pass (and for any local route check here): scratch DB via
  `AGENT_MONITORING_DB_PATH`, dummy `AGENT_MONITORING_OIDC_*` + a 32+ byte
  `AGENT_MONITORING_SESSION_SECRET`, cookies minted with `auth.create_session_token`
  (`agent_platform_session`, `agent_platform_csrf`), `.venv/bin/agent-cli serve --port 8000` +
  `npx vite --port 5173`, Playwright chromium, SPA base path `/app/`;
  `AGENT_ORCHESTRATOR_MAX_WORKERS=0` holds a job `queued` when you need to freeze one mid-flight.

## Steps

1. **Migration `0062_dossier_title`** (both backends, one code path): add `dossiers.title`
   (Text, nullable) via `batch_alter_table` exactly as `0061_user_profile_names.py` does; `down_revision = "0061_user_profile_names"`. No backfill, no data fix-up (ADR 0183 §4).
2. **Store helpers through the `db.py` seam** (SQLite + Postgres): one narrow write — set a
   **still-open** dossier's `title` (the job's replace path); and the intake path writes the
   fallback at creation. A closed dossier is never touched; there is no other writer.
3. **Intake fallback (VD5):** in the shared open path (`api_open_dossier` → the dossier-creation
   helper), compute and store `<Kind>: <first ~8 words of request_text>` synchronously — the kind
   label from the same source of truth as `WORK_KINDS` (a server-side constant mirroring
   `RaiseRequestModal.tsx:26–38` — one list per language, two runtimes; name the pairing in a
   comment on both). No model call.
4. **Job heading pass (VD3):** in `cmd_open_dossier`, after the persona pass: prompt the LLM for a
   few words summarising the request (target ≤ 8 words / 60 chars), store the heading through the
   helper from step 2. Trim/normalise output before storage (Review Note 3). Fail-open (VD4): on
   any failure, record a named note (`heading_error` — same pattern as phase-b/54's
   `suggestion_error`) in the run report and the stored payload, keep the fallback, end `succeeded`.
5. **Read shape:** the dossier read (and `GET /api/sessions`' joined request fields per VD6) expose
   `title` plus the derived fallback (or the derived value alone when `title` is null) and the
   `heading_error` note, so the SPA never re-derives the prefix (Review Note 4: the kind correction
   re-derives server-side).
6. Run the full suite; verify the checkpoint criteria below; only then start task 02.

## Evaluation Criteria

All verified with real signals, not self-report:

1. `.venv/bin/python -m pytest` exits 0; report the real before/after counts in the log entry.
2. Migration: `alembic` upgrade on a scratch SQLite DB shows `dossiers.title` present and nullable;
   downgrade removes it; the Postgres mirror is either run against a live Postgres or named as not
   verified in the log entry (phase-b/54's precedent).
3. Intake: `POST /api/orgs/{org_id}/dossiers` with request text "Checkout fails when a discount code
   is applied" and kind `bug` stores `title` = "Bug: Checkout fails when a discount code…" (≤ 8
   words after the prefix) in the **same** response — assert via the API response or a direct row
   read; the response time shows no model call.
4. Job: with LLM credentials configured, `open-dossier` replaces the fallback with a different
   stored `title` and the run report names the request (already true, ADR 0182 §3) and the new
   heading's provenance; with credentials **absent or failing**, the run still ends `succeeded`, the
   fallback `title` is unchanged, and a `heading_error` note is readable in the run report and
   stored payload.
5. Prefix correctness: a `tech_debt` request's heading starts "Tech debt: "; a PR-linked `bug`
   request's heading starts "Bug: " (never "PR: "); a kind corrected at level-1 re-renders the
   prefix from the corrected kind.
6. Legacy row: a dossier row created before `0062` (title null) reads through the API with a
   non-blank derived heading and no error.

## Close the loop

Per [ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md):
the diary entry lands **once**, at the end of task 02, in `docs/status/phase-b-implementation-log.md`
(spec lane; name stream `frontend-ux` in it) — not in this task file's step. Update nothing between
generated markers. Do not commit (K8).
