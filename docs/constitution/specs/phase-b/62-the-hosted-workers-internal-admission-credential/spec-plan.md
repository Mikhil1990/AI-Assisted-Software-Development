# Spec Plan: the hosted worker's internal admission credential

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **R21** — [unit-catalog.md](../../../../roadmap/unit-catalog.md) (aftermath of R19, unit not yet catalogued before this session).
**Governing ADR:** [0191](../../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)
(amends the credential model only; the admission boundary itself is untouched).
**Builds on:** [ADR 0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
(the admission boundary, fail-closed), [ADR 0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§5/§7 (one level-2 job per repo; the completeness invariant against allowlists), [ADR 0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4 (`AGENT_PLATFORM_HOSTED_WORKER=1`, the orchestrator's `job_env`), [ADR 0152](../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§3 (`identity=None` for the worker's writes — unchanged), [ADR 0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(a token never decides), [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
(the external PAT's shape, unchanged), [ADR 0060](../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
(the catcher's own scoped outbound PAT — a different population, untouched).

**Read ADR 0191 in full first.** All seven implementation-shape decisions are closed by the
product owner and restated below as VD1–VD7 — **a task file states them, it never re-opens them**,
and never phrases one as a fork (e.g. "either mint an internal credential or reuse a human's PAT" —
that choice is already made).

**Status:** `partial` · 2026-09-22 · unit R21 · tests 689 → 689 · decisions closed 2026-09-22
([ADR 0191](../../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md),
all seven decisions VD1–VD7). **`tasks/01`+`02` built** this session — credential store + migration
`0064` (`01`); orchestrator injection, refusal wording, `doctor` check, docs (`02`); no new tests
(K7). **`tasks/03` is the only step left** — a live deploy against the production App Service +
re-dispatch of the four originally-failed jobs, a separate session; it flips this line to `built`.
Stream `deployment`.

---

## Start here

- **What this delivers, in one sentence:** the hosted worker's packet-admission read is satisfied
  by a platform-minted, per-org, encrypted-at-rest credential injected at dispatch — never a
  person's PAT — closing the read/write asymmetry ADR 0191's Context names (writes already ran
  with `identity=None`; only reads demanded a human).
- **The session unit is a named group — two sessions:**
  - **Session 1 — `tasks/01` + `tasks/02`** (this session). `01` is the credential store, minting,
    rotation and identity resolution; `02` is the orchestrator injection, the refusal wording, the
    `doctor` check and the doc reconcile. `01`'s criteria are verified in full before `02` starts.
  - **Session 2 — `tasks/03`** (a live cloud deploy + a real signed-packet round trip against the
    production App Service; not touched by this spec's session 1).
- **Test baseline:** CLAUDE.md §8 expected `≥ 691 passed`. **Actual, recorded this session:
  `689 passed, 12 skipped`** (`uv run pytest`, 2026-09-22, before any edit) — 2 fewer than the
  documented figure. Named plainly rather than absorbed, per the session brief: this is a
  pre-existing drift in the baseline, not something this session caused (no edits had been made
  yet), and it is not investigated further here — the close-out entry records both this number and
  the post-session count so the next session inherits the true baseline. `uv` was found to have a
  dangling pipx symlink at the start of this session (`~/.local/bin/uv` pointed at a venv path that
  no longer existed) — fixed with `pipx reinstall uv` rather than falling back to
  `.venv/bin/python -m pytest`, since the fallback venv already carried a working `pytest` and a
  repair was straightforward. If `uv` is broken again in a later session, either repair it the same
  way or use `.venv/bin/python -m pytest` and say which was used.
- **What is genuinely wrong today, verified against source 2026-09-22 (ADR 0191's Context, re-checked):**
  1. `require_admitted_packet` (`agent_core/packet_admission.py:92-129`) reads
     `os.environ.get("AGENT_PLATFORM_PAT")`; the live App Service carries none; every level-2 job
     dies at the `REFUSAL_UNREACHABLE` branch, verbatim: *"AGENT_PLATFORM_PAT is not set, so the
     packet admission check cannot reach the hosted app. There is no offline override (ADR 0101
     §2)."* Four real jobs died this way (`aafb6edd`, `51706d31`, `ee11e3cc`, `3ddde520`).
  2. A second, near-identical PAT read lives in `format_refusal` (`:279`) and a third
     `os.environ.get("AGENT_PLATFORM_PAT")` site does not exist beyond these two — confirmed by
     grep; both call sites need the new §6 wording under the hosted-worker marker.
  3. `get_identity` (`agent_monitoring/api/_helpers.py:5515-5577`) has exactly **two** branches
     today (cookie, bearer PAT via `api_tokens`) then a `401` fallback at `:5577` — no internal-
     credential branch exists.
  4. The orchestrator (`agent_core/orchestrator.py:233-253`) already resolves `job_org_id =
     job["tenant_id"]` at `:237`, before building `job_env = {**os.environ,
     "AGENT_PLATFORM_HOSTED_WORKER": "1"}` at `:251` — the exact seam ADR 0191 §4 names, and it
     carries no credential today.
  5. No `internal_service_credentials` table, no Fernet/cryptography use anywhere in this repo
     (only `agent_core/cloud_issuer.py` uses `cryptography` for RSA key loading — unrelated), no
     `auth.generate_internal_credential`, no org-creation mint hook, no lazy-mint/rotation resolver,
     no `doctor` hosted-worker check.
- **What is NOT absent, and must not be rebuilt:**
  - The store-function pattern: `api_tokens` functions in `db_sqlite.py:4523-4569` /
    `db_postgres.py:4417-4467` — identical names/signatures in both backend files, re-exported
    verbatim from `db.py`'s two import blocks (alphabetical). **Copy this shape exactly** for
    `internal_service_credentials`; do not invent a different pattern.
  - PAT minting shape: `auth.hash_api_token` (plain sha256, `auth.py:329`), `auth.generate_api_token`
    (`:333-338`, returns `(plaintext, prefix, token_hash)`, only prefix+hash persist). The new
    `auth.generate_internal_credential` reuses `hash_api_token` for the hash column and only adds
    Fernet for the encrypted-plaintext column (ADR 0191 §2) — it does not reinvent hashing.
  - The HTTP transport: `agent_core/hosted_client.py` is stdlib-only and every function already
    takes a `pat: str` and sends `Authorization: Bearer {pat}` (`get_packet` at `:492`/`:509`,
    `probe_hosted` — reused as-is by `doctor`'s hosted-worker check). No new transport code.
  - The secrets pattern: `agent_core/secrets.default_resolver().resolve(name, env_var=...)`, used
    with no `tenant_env` for platform-wide (non-tenant) secrets exactly as
    `agent_core/git_credentials.py:97-101` reads `github-app-private-key`. Reuse it for
    `INTERNAL_CREDENTIAL_ENCRYPTION_KEY`; do not invent a second secrets mechanism.
  - `PyJWT[crypto]>=2.8.0` already pulls `cryptography` transitively (v49.0.0 resolved in
    `uv.lock`) — promoting it to a direct `pyproject.toml` dependency (K2, user-confirmed) is one
    lockfile line, not a new install surface.
- **Two corrections to how this work was scoped before the session started** (named plainly rather
  than silently redirected):
  1. `map/05-surface-map.md` has **no "§6.1" packet-read allowlist** — its own §6.1 is the webhook
     trigger/adapter contract table (an unrelated concept). The actual packet-read GET routes live
     in the `### JSON API` table around `05-surface-map.md:214-215`; the new allowlist rows for the
     internal-credential auth path belong there, and as a short new prose note near the existing
     "Deliberately unauthenticated routes" section (`:1590-1615`) describing this as a third,
     differently-authenticated caller class (scoped, non-cookie, non-PAT) — not a sibling of that
     section's actually-unauthenticated routes.
  2. There is **no `map/06`** — the map folder holds exactly five files (`01`–`05`,
     `map/README.md`). The `doctor` hosted-worker behavior is a CLI runtime flow, so its row belongs
     in [`03-runtime-flows.md`](../../../product/map/03-runtime-flows.md), not a nonexistent `06`.
- **Out of scope, named so nobody widens into it:** re-arguing any of ADR 0191's seven decisions;
  DB-direct admission; a grace window on rotation; an offline override or `--no-packet-check` flag;
  changing `require_admitted_packet`'s own env-var contract (it still reads `AGENT_PLATFORM_PAT` —
  only the value differs by caller); the webhook catcher's own PAT (ADR 0060, a different
  population); tasks/03's live deploy and re-dispatch of the four failed jobs.

---

## Verified Decisions

Closed 2026-09-22 in the product owner's ADR 0191 session. **A task file states these; it never
re-opens them.**

| # | Decision |
|---|---|
| **VD1** | **New token class, own table.** `internal_service_credentials` — never a row in `api_tokens`, never a synthetic `users` row, never minted through `POST /api/tokens`. Columns (ADR 0191 §1, the user's prompt): `id`, `org_id` (unique — one live credential per org, always), `name`, `token_hash` (sha256 via the existing `auth.hash_api_token`), `token_encrypted` (Fernet), `prefix`, `expires_at`, `rotated_at`, `created_at`, `revoked_at`. |
| **VD2** | **Storage is encrypted at rest with a server-side key** (ADR 0191 §2) — both a `token_hash` for the unchanged bearer-lookup verification and `token_encrypted` (Fernet) for retrievable plaintext, key sourced via `default_resolver().resolve("internal-credential-encryption-key", env_var="INTERNAL_CREDENTIAL_ENCRYPTION_KEY")`. The retrievable-at-rest risk is named and accepted in the ADR — not re-litigated here. |
| **VD3** | **90-day lifetime, lazy proactive rotation at dispatch, immediate cutover, no grace window** (ADR 0191 §3). Missing, expired, or within 7 days of expiry ⇒ mint fresh, revoke the old hash immediately, return the current plaintext. Queued jobs are safe by construction — injection happens at dispatch (VD4), not at enqueue. |
| **VD4** | **Injection point is the orchestrator's existing `job_env` seam**, per job, at dispatch (`orchestrator.py:233-253`, alongside `AGENT_PLATFORM_HOSTED_WORKER=1`). `require_admitted_packet` does not change — it keeps reading `AGENT_PLATFORM_PAT` from the environment; only the *value* a hosted job sees differs from a developer's own PAT. Resolution failure: record the reason on the job row (advisory — the existing `jobs.error` text column, not a new one; no migration), log it, start the job without the variable. One code path — a gated job then refuses with the full §6 diagnosis; a non-gated job never fails on a credential it doesn't need. |
| **VD5** | **Backfill is first-use lazy mint — no migration.** Orgs created before this change get their internal credential the first time the orchestrator dispatches one of their jobs (same code as VD3's rotation path). Orgs created after get theirs at org creation (`_consume_founder_link()`, `agent_monitoring/api/_app.py:356`, the only live org-creation path — `api_create_org` at `:397` is a dead 403 stub, unit P8/ADR 0091, and needs no hook). |
| **VD6** | **Refusal wording never suggests a personal token on the worker path** (ADR 0191 §6). When `AGENT_PLATFORM_HOSTED_WORKER=1` is set, both `os.environ.get("AGENT_PLATFORM_PAT")` sites in `packet_admission.py` (`:116` no-PAT branch, `:279` inside `format_refusal`) name: the required packet type, that the packet is signed and waiting (with its id — true by construction, since the caller only ever receives a `packet_id` from a hand-off cut at signing, ADR 0103 §5), that the platform's internal admission credential for this org is what failed, and that the route through is platform-side (re-dispatch via a fresh `POST /api/jobs` with the original argv, once resolved). Developer-machine wording is unchanged. |
| **VD7** | **`doctor` gains a hosted-worker-mode check** (ADR 0191 §7). Under `AGENT_PLATFORM_HOSTED_WORKER=1`, report per-org credential liveness (live / expiring / missing) and probe the hosted app with one resolved credential (reusing `hosted_client.probe_hosted`, unchanged). Developer-mode `doctor` (the personal-PAT check) is untouched. |

---

## Review Notes

The regressions that pass a naive reading of the criteria. **Read these now.**

1. **The internal branch quietly satisfying a persona or membership check.** `get_identity`'s new
   branch returns `Identity(org_id=..., user_id=None, email=None, auth_source="internal")`.
   `_require_assigned_or_substitute` and its siblings guard every `identity.user_id and ...`
   comparison, so `user_id=None` already falls through to the forbidden branch (verified against
   `agent_monitoring/api/_helpers.py:1792-1809` this session) — but a criterion must actually call a
   persona-gated route with this identity and assert `403`, never `500`, never a silent pass.
2. **A route the runtime never calls accepting the internal credential.** The internal branch must
   satisfy only the packet-read GET routes the hosted worker's own admission call reaches (starting
   with `GET /api/packets/{packet_id}`) — not every GET, and no route that decides anything.
   Enumerate the allowlist explicitly in the map/05 note; do not leave it implicit.
3. **A grace window creeping back in.** VD3 is immediate cutover — verify a rotated credential's old
   hash returns unauthenticated (401 at the identity layer, since `get_api_token_by_hash`-equivalent
   filters `revoked_at IS NULL`) on the very next call, not after some window.
4. **A missing credential killing a job that never needed one.** Only a job that actually calls
   `require_admitted_packet` fails on a missing credential; every other job type starts normally
   with `AGENT_PLATFORM_PAT` simply absent from `job_env`, exactly as it is today for jobs that never
   read that variable.
5. **Writing the advisory failure note into the wrong column, or in a way `complete_job` silently
   erases and nobody notices.** `complete_job` (`db_sqlite.py:1217`) always overwrites `error` with
   its own `error=` argument (default `None`) on completion. This is accepted — the note is
   dispatch-time advisory, not a permanent record — but the task file must say so plainly rather
   than implying the note survives a successful run.
6. **`doctor`'s developer-mode branch changing shape.** The existing `AGENT_PLATFORM_PAT set` /
   `hosted app reachable + authenticated` checks (`agent_core/cli/jobs.py:292-314`) must print
   identically outside the hosted-worker marker — the new checks are additive, gated, and appended,
   never a replacement.
7. **The two `AGENT_PLATFORM_PAT` doc mentions in `docs/help/onboarding.md` being rewritten as if
   they now describe the internal credential.** They describe the developer's own PAT flow, which
   this ADR does not touch; only the clarifying "this variable now names two different credentials"
   sentence belongs there (ADR 0191's own closing line), not a rewrite of the whole section.

---

## Evaluation Criteria (spec level — each task file carries its own)

1. Migration applies clean on SQLite (`upgrade` → `downgrade` → `upgrade`, schema printed each way);
   Postgres round-trip run if a local instance is reachable, else named as owed.
2. The `internal_service_credentials` store functions round-trip identically across
   `db_sqlite.py`/`db_postgres.py`/`db.py`'s re-export, printed from a scratch script.
3. A mint → inject → `require_admitted_packet` round trip admits a real signed packet through the
   hosted API over HTTP (a local `agent-cli serve` process or `TestClient`), printed pass/fail.
4. A rotated credential's old hash is refused immediately (401-equivalent at `get_identity`) — no
   grace window.
5. `get_identity` on an internal bearer returns `auth_source="internal"`, `user_id=None`; a
   persona-gated route called with that identity returns `403`, never `500`.
6. A job whose org's credential resolution fails still starts, and its `require_admitted_packet`
   refusal matches VD6's wording verbatim — printed and diffed against the exact string.
7. `doctor` run with `AGENT_PLATFORM_HOSTED_WORKER=1` set prints one credential-liveness line per
   seeded org and a probe result; run without the marker, its output is byte-identical to before
   this session's changes.
8. `uv run pytest` real count recorded, compared against the `689 passed, 12 skipped` baseline
   recorded this session; every criterion here met or named-unverified with why, in the
   implementation log.
9. `docs/status/deployment.md` carries one dated entry (not two); `map/05`, `map/03`,
   `architecture/07`, and `docs/help/onboarding.md` are reconciled per the two corrections above.
