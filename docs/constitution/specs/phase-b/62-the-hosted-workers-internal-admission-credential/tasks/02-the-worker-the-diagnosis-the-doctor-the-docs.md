# Task 02 — The worker, the diagnosis, the doctor, the docs

**Spec:** [phase-b/62](../spec-plan.md) · **ADR:** [0191](../../../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)
**Session:** 1 (second of two; starts only after `tasks/01`'s criteria are verified in full).
**Migration:** none. **New tests:** none unless the user asks (K7).

---

## ⚠️ Before you start

- Confirm `tasks/01`'s six Evaluation Criteria are recorded verified in this session's working
  notes before starting here — if any is not, stop and say so rather than building on an unverified
  store.
- Read ADR 0191 §4, §6, §7 in full, and the spec's **VD4, VD6, VD7**, **Review Notes 4, 5, 6, 7**.
- Read `agent_core/orchestrator.py:233-260` (`_run_job`, the `job_env` construction) and
  `agent_core/packet_admission.py` in full (both `os.environ.get("AGENT_PLATFORM_PAT")` sites, at
  `:116` and `:279`, and the exact refusal text at `:117-129`) — **do not change
  `require_admitted_packet`'s parameter or env-var contract**, only the message text under the
  hosted-worker marker.
- Read `agent_core/cli/jobs.py:269-360` (`cmd_doctor`) in full — the new hosted-worker checks are
  additive tuples appended to the existing `checks` list, never a replacement of the developer-mode
  checks (Review Note 6).
- Read `db_sqlite.py:1080-1103` (`create_job`, `get_job`) and `db_sqlite.py:1217-1222`
  (`complete_job`) — confirm the `jobs.error` column's semantics (Review Note 5: `complete_job`
  always overwrites it) before deciding how to record the dispatch-time advisory note.

## Steps

1. **Orchestrator injection** (`orchestrator.py:233-253`): after `job_org_id = job["tenant_id"]`
   (`:237`) and before `job_env` is built, call `auth.resolve_internal_credential(conn, job_org_id)`
   (the same `conn` `_run_job` already holds) inside a `try/except`. On success, add
   `"AGENT_PLATFORM_PAT": plaintext` to the `job_env` dict alongside
   `"AGENT_PLATFORM_HOSTED_WORKER": "1"`. On failure (any exception — DB error, secrets-resolver
   error, encryption-key missing): log a warning naming the org and the reason, write the reason
   into the job row's `error` column via a direct `UPDATE jobs SET error = ? WHERE job_id = ?` (no
   new store function needed for a one-line advisory `UPDATE`; do not route through `complete_job`,
   which would end the job), and start the subprocess **without** `AGENT_PLATFORM_PAT` in its env —
   one code path, matching VD4. A job whose action never calls `require_admitted_packet` completes
   normally; only a gated one refuses, via `packet_admission.py`'s own check (Step 2).
2. **Refusal wording — both sites in `packet_admission.py`:**
   - `:117-129` (no `pat` at all): wrap in `if os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") ==
     "1":` — raise `PacketAdmissionError(reason=REFUSAL_UNREACHABLE, expected_type=expected_type,
     detail=(...))` naming, in one message: the required packet type (`expected_type`), that the
     packet `packet_id` is signed and waiting, that the platform's internal admission credential for
     this org could not be resolved, and that resolution is platform-side — re-dispatch via a fresh
     `POST /api/jobs` with the original argv once it resolves (ADR 0191 §6). The existing
     "AGENT_PLATFORM_PAT is not set..." message stays as the `else` branch for the developer path.
   - `:279` inside `format_refusal` (used to build `_resolve_assignment`'s fallback pat for the
     "three ways through" printout): same marker check: under the hosted-worker marker, `pat`
     resolution failing here should not fall through to the developer-facing "no hosted credentials"
     wording — reuse the §6 phrasing so a printed refusal is self-consistent end to end.
   - Never suggest minting a personal token under the hosted-worker marker (VD6, Review Note 7)
     — the existing developer-path wording elsewhere in the file is untouched.
3. **`doctor` hosted-worker check** (`agent_core/cli/jobs.py`, inside `cmd_doctor`, appended after
   the existing checks, before the `width = max(...)` line): `if os.environ.get(
   "AGENT_PLATFORM_HOSTED_WORKER") == "1":` — open a connection, call `db.list_all_orgs(conn)`
   (added in `tasks/01`), and for each org call `db.get_internal_service_credential_by_org`,
   appending one `(label, passed, detail)` tuple per org: `passed=True, detail="live, expires
   <date>"` / `"expiring in N days"` (within the 7-day window) / `passed=False, detail="missing"`.
   Then probe once with one resolved credential (any org's, or skip the probe with a note if there
   are none) via the existing `hosted_client.probe_hosted` — no new transport code. Developer-mode
   `doctor` (no marker set) must print byte-identical output to before this task.
4. **Docs reconcile:**
   - `map/03-runtime-flows.md`: one new numbered flow entry (or an addition to `doctor`'s existing
     one if it has a row) for the hosted-worker credential check, matching the file's existing
     step-numbering convention. **Not `map/06`** — it does not exist (spec correction #2).
   - `map/05-surface-map.md`: the internal-credential-auth prose note and env-var row from
     `tasks/01` Step 8 should already be in place; add one line to the orchestrator's existing
     description (if `map/05` documents `job_env`/`AGENT_PLATFORM_HOSTED_WORKER` today — check
     before assuming, and add one if it's missing) noting `AGENT_PLATFORM_PAT` is now injected
     per-job from the resolved internal credential, not just passed through from the process
     environment.
   - `docs/architecture/07-deployment-view.md`: at `:60`'s `AGENT_PLATFORM_PAT` table row, add one
     sentence: the same variable name is also the injection point for the hosted worker's own
     platform-minted credential (ADR 0191) — a developer's row in this table is unaffected; the
     App Service's environment carries the other one, set by the orchestrator, never by hand.
   - `docs/help/onboarding.md`: at `:1068`'s "What's still genuinely manual" bullet or immediately
     after §3.1, add one clarifying sentence (not a rewrite, Review Note 7): `AGENT_PLATFORM_PAT` now
     names two different credentials depending on who sets it — a developer's own personal token
     here, and the platform's own internal per-org credential inside a hosted job's environment,
     which nobody sets by hand.
5. **Close the loop:**
   - Flip the spec's Status line: `tasks/01+02 built 2026-09-22 (pytest owed to the user, K7);
     tasks/03 not started`.
   - Add a unit-catalog row for **R21** (docs/roadmap/unit-catalog.md, alongside R19/R20) pointing
     at this spec, one line per the existing table's format.
   - Append **one** dated entry to `docs/status/deployment.md` (ADR 0066 — one diary, not two):
     test counts before/after (the `689 passed, 12 skipped` baseline and the real post-session
     count), every criterion met or named-unverified with why, files touched, and exactly where
     `tasks/03` starts (a live deploy needs the encryption-key app setting provisioned in Key Vault
     first — name that as the session-2 precondition).

## Correction found and fixed during this session (read before assuming Step 1 is complete)

Injecting `AGENT_PLATFORM_PAT` into **every** hosted job's env (VD4 — no allowlist of gated
actions) collides with an existing, pre-ADR-0191 idiom used in `agent_core/cli/reporting.py`
(`_post_or_spool_baseline`) and `agent_core/cli/onboard.py` (`_post_or_spool_profile_answer`,
`_discover_and_report_docs_mirror`): each detects "I am the hosted worker" by **credential
absence** (`not have_creds and org_id`) and, in that case, writes directly to the DB through the
route's own ingest function rather than making an HTTP call. After this session's orchestrator
change, a hosted job's env always carries *some* `AGENT_PLATFORM_PAT` value — the internal,
`GET /api/packets/{packet_id}`-only credential — so `have_creds` would now be `True` even for these
non-packet-admission callers, sending them down the HTTP branch, where the internal credential's
route restriction (this task's Step 2, and `tasks/01`'s `get_identity` scoping) would 403 them. That
is a real regression: these paths previously degraded gracefully to a direct DB write; they would
now error where they used to succeed.

**Fixed in this session** by making "hosted worker" detection explicit (`os.environ.get
("AGENT_PLATFORM_HOSTED_WORKER") == "1"`) rather than implicit (credential absence) in these three
functions — the same shape `agent_core/cli/plan_build.py:384` already used for exactly this reason
before this session existed. Verified with a scratch script: a hosted-worker env with the internal
credential set still takes the DB-direct path for `_post_or_spool_baseline`.

**Not audited exhaustively:** other `AGENT_PLATFORM_PAT` readers in `agent_core/cli/` (`native.py`,
`infra.py`, `tenant_registry.py`) were checked and found to run only on a developer's own machine or
in the separate webhook-catcher process (ADR 0060, untouched by this ADR), never inside
`JobWorkerPool._run_job`'s subprocess — so they are not exposed to this collision. If a future
hosted job action reads `AGENT_PLATFORM_PAT` under an implicit "absence means hosted worker"
assumption, it needs the same explicit-marker fix.

## Evaluation Criteria

1. A job dispatched for a seeded org with a resolvable credential carries `AGENT_PLATFORM_PAT` in
   its subprocess env (print `job_env` minus the plaintext's value, showing the key is present).
2. A job dispatched for an org whose credential resolution is forced to fail (monkeypatch the
   resolver to raise) still starts, its `jobs.error` column carries the reason (print before/after),
   and it has no `AGENT_PLATFORM_PAT` in its env.
3. Calling `require_admitted_packet` with `AGENT_PLATFORM_HOSTED_WORKER=1` set and no PAT prints the
   §6 wording verbatim (packet type, packet id, "signed and waiting", the internal-credential
   diagnosis, the re-dispatch instruction) — diffed against the exact expected string. The same call
   without the marker still prints the original developer-facing wording, unchanged.
4. `doctor` run with `AGENT_PLATFORM_HOSTED_WORKER=1` against a seeded DB prints one line per org
   (live/expiring/missing) plus a probe result; run without the marker, its output diffs as
   byte-identical to a `doctor` run captured before this task's edits.
5. `grep -rn "AGENT_PLATFORM_PAT" agent_core agent_monitoring` shows exactly the sites named in
   this task and `tasks/01`'s `get_identity` branch — no third, unaccounted-for site introduced.
6. `uv run pytest` — count recorded; compared against `tasks/01`'s post-migration count.
7. `python scripts/spec_status_rollup.py --check` passes after the Status-line flip (or names why
   not, if the script requires a different invocation than expected — confirm its actual CLI first).
8. Every doc file named in Step 4 has a diff; `docs/status/deployment.md` has exactly one new dated
   entry for this session.
