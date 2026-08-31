# Task 01: Write-time URL validation and git-output redaction

**Spec:** [Provider-agnostic repository access & local-first onboarding](../spec-plan.md) — Implementation Plan step 1 (Planned Scope 1–2)
**Governing ADR:** [0070](../../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §5 (allowlist) and §3 (redaction)
**Status:** **built 2026-09-01** — Steps 1–4 done and verified (impl log). **Step 5 (sandbox the hosted clone) was moved to `tasks/03`** by user decision 2026-09-01: it is not achievable without restructuring `RepoOnboarder.run` (the indexer/docs-bridge run in-process; `_sandboxed_env` also strips `DATABASE_URL`, which the per-step `onboarding_state` persistence needs) — and `tasks/03` already restructures the onboarding execution path for local-first, so the split belongs there. Planned Scope row 3, and this task's two sandbox Evaluation Criteria, now live in `tasks/03`.
**Depends on:** nothing. This is the first task and touches no credential logic — build it first so the hosted path is safe before `tasks/02` starts handing it secrets.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → expected **312 passed** (2026-08-31, after unit P7).
`uv run alembic heads` → expected `0026_org_runtime_config`. Any failure after your first edit is
yours.

**2. There are no forks.** Where a step reads like a choice, the alternative is named and rejected in
[ADR 0070](../../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§ Rejected alternatives. In particular:
- Validation happens **at write time**, in `POST /api/orgs/{org_id}/repos` — not at clone time. By
  clone time the bad value is already stored and already served by the read endpoints.
- The clone is sandboxed by **calling the existing `agent_core/sandbox.py`**. Do not write a second
  isolation mechanism, and do not relax an existing limit (`K10`).

**3. Traps specific to this task:**
- **`sandbox.py` defaults to `--network none`.** A clone needs egress to the git host. Give the clone
  step its **own** network policy at the call site; if you find yourself editing `DEFAULT_NETWORK` or
  `resolve_sandbox_config`'s defaults, stop — that widens every LLM-patch test run (`K10`, and Review
  Note 3).
- **Existing rows may already contain a PAT** in `remote_url`. Validation is for *new* writes.
  Do **not** rewrite stored URLs — that would leave the customer believing a leaked token is safe.
  Detect and surface instead (step 4).
- **`_enqueue_reindex_job` is shared** by the checklist onboard, `/reindex`, and the push webhook.
  Anything you change there changes all three.
- **Redaction must be applied at every boundary**, not once: `on_progress(..., {"error": str(exc)})` in
  `RepoOnboarder.run`, the `RepoOnboarderError` message in `_clone`, and any `logger` call.

**4. Do not add tests unless this task's Evaluation Criteria name them** (`K7`). They name three. Run
the full existing suite regardless.

---

## Steps

1. **`_validate_remote_url(url) -> None` in `agent_monitoring/api.py`**, beside the existing
   `_validate_binding_reference` (~719) and following its shape (raise `HTTPException(422, detail=…)`
   naming what was rejected). Rules, all of them:
   - Scheme is `https://`, `ssh://`, or the `git@host:owner/repo` SCP form. Everything else is
     rejected — explicitly including `file://`, `ext::`, `git://`, `http://`.
   - The value must not begin with `-` (git argument injection).
   - The value must not contain a `user:pass@` / `user@` credential in the authority component of an
     `https://` URL. (`git@host:…` is the SSH form and is allowed — match on the scheme, not on `@`.)
   - Reject a value containing a newline, a null byte, or a space.

2. **Call it from `POST /api/orgs/{org_id}/repos`** (`api_create_repo`, ~1930), before
   `db.create_repo_connection`. Nothing is stored on rejection.

3. **`redact_git_output(text, secrets=()) -> str`** — a pure function in `agent_core/` (importable by
   both `onboarding.py` and the CLI). It replaces (a) each string in `secrets` and (b) anything
   matching the `://user:pass@` form, with `***`. Apply it in `RepoOnboarder._clone`'s error path,
   in `RepoOnboarder.run`'s three `notify(..., "error", {"error": str(exc)})` sites, and in any
   `logger` call carrying git output.

4. **Surface a legacy credential-bearing URL as an admin action.** On
   `GET /api/orgs/{org_id}/repos/{repo_id}/onboarding`, if the stored `remote_url` contains embedded
   credentials, include a flag (e.g. `"credential_in_url": true`) so the checklist can tell the admin
   to rotate that token and re-enter the URL. **Do not modify the stored value.**

5. **~~Run the hosted clone/index/docs-bridge inside the sandbox.~~ MOVED TO `tasks/03`**
   (user decision 2026-09-01). Faithfully sandboxing the clone/index/docs-bridge span while running
   baseline derivation outside it requires restructuring `RepoOnboarder.run` — the indexer and
   docs-bridge run in-process, and `_sandboxed_env` also strips `DATABASE_URL`, which the per-step
   `onboarding_state` persistence in `cmd_onboard_repo` depends on. `tasks/03` already splits the
   onboarding execution path (local runtime reports over HTTP, no direct DB access), so the sandboxed
   hosted span is built there on that seam. See `tasks/03` Step 8.

---

## Evaluation Criteria

- [ ] `POST /api/orgs/{id}/repos` returns `422`, and stores nothing, for each of: `ext::sh -c whoami`,
      `file:///etc`, `--upload-pack=touch /tmp/x`, `https://u:t0ken@github.com/o/r.git`,
      `git://host/r.git`, and a URL containing a newline. (test ships here)
- [ ] `POST /api/orgs/{id}/repos` returns `201`/`200` for `https://github.com/o/r.git`,
      `git@github.com:o/r.git`, and `ssh://git@ado.example/o/r`. (test ships here)
- [ ] `redact_git_output("fatal: https://u:abc123@h/r not found", ["abc123"])` contains neither
      `abc123` nor `u:`. (test ships here)
- [ ] A clone failure on a URL that contains a credential produces an `onboarding_state` whose
      `steps.repo_reachable.error` contains `***` and no credential substring — verified by reading the
      row, not by reading the code.
- [x] `git diff` shows **no** change to `DEFAULT_NETWORK`, `DEFAULT_MEMORY`, `DEFAULT_CPUS`,
      `DEFAULT_TIMEOUT_SECONDS`, or `cli_config.resolve_sandbox_config`'s defaults. (`sandbox.py` untouched)
- [x] `uv run pytest` ≥ the recorded baseline, and the three new tests pass. (312 → 318)
- [→] *env absent from the sandboxed subprocess* and *public hosted onboard still works under the
      sandbox* — **moved to `tasks/03`** with Step 5.
