> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Backend / UI — Phase B v1 built (2026-08-10)

[roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui) v1
is code-complete: `agent-cli` local commands now record run history and a Code Correction
PR now lands in a real approval inbox instead of only an ordinary GitHub PR notification.
The multi-tenant/RBAC/orchestrator parts of the full specs stay deferred (Phase B v2+).

- `agent_monitoring/db.py` — SQLite store (`runs`, `context_snapshots`, `approvals` tables,
  no migration framework — additive `CREATE TABLE IF NOT EXISTS`). `agent_monitoring/history.py`'s
  `AgentHistoryEngine` dual-writes here alongside the existing JSONL log (a SQLite failure
  is logged and swallowed, never breaks the JSONL write).
- `agent_monitoring/instrumentation.py` — thin wrapper `cmd_review`/`cmd_impact`/`cmd_correct`
  in `agent_core/cli.py` call to start/finish a run record and persist the `ContextBus`
  snapshot. Run recording starts only after the credentials/dry-run/no-incident checks pass
  (i.e. once real agent execution begins) — dry-runs and early no-op exits are deliberately
  not recorded as runs in v1.
- `agent_monitoring/api.py` — FastAPI app (`agent-cli serve`, needs `uv sync --extra
  monitoring`), binds `127.0.0.1` only, no auth. JSON endpoints under `/api/*`
  (`/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/context`, `/api/approvals`,
  `POST /api/approvals/{id}/approve|reject`) plus server-rendered pages at `/` (run
  history), `/runs/{id}` (detail + the read-only pipeline-stage canvas), `/approvals`
  (inbox). **Refinement vs. the original plan:** approve/reject use plain HTML forms
  (`/ui/approvals/{id}/approve|reject`, full-page POST/redirect) rather than htmx —
  same "no build step, no JS framework" goal, but avoids adding htmx as an external
  asset/CDN dependency; the JSON API still exists separately under `/api/*` for
  programmatic use.
- `agent_core/eval_harness.py` — minimal eval/regression harness (`agent-cli eval`),
  replays fixture diffs (`tests/fixtures/eval_cases/<case>/`) through Product
  Understanding → Incident Learning → Change Impact Analysis and diffs the report
  against a saved-good expected file. No scoring rubric, no CI gate — drift detection only.
- `tests/` — top-level pytest suite (50 tests as of this writing) covering the SQLite
  layer, dual-write, CLI instrumentation (via a stub `LLMClient`, no real API calls),
  the FastAPI app (JSON + HTML routes), the eval harness, and the pre-apply HITL gate.
  Run with `uv sync --extra dev --extra monitoring && uv run pytest`.
- **Pre-apply HITL gate — ✅ built 2026-08-11:** `agent-cli correct --require-patch-approval`
  pauses `CodeCorrectionAgent` after patch generation, before it ever touches the repo —
  a `code_correction_patch` approval must be resolved via the API/UI before apply/test/push/PR
  runs. See [roadmap/implementation-plan.md § Phase B](../roadmap/implementation-plan.md#phase-b-agent-monitoring--human-platform-backendui)
  for the full mechanism.

Still not built: RBAC/multi-user, notification routing (Slack/Teams/email), SLA tracking,
cost/token capture, prompt-version stamping — all tracked as Phase B v2+.

**2026-08-16 — React/Vite SPA frontend — ✅ built.** `agent_monitoring/frontend/` (React +
Vite + TypeScript) closes the three gaps a competitive scan of LangSmith/Langfuse/LangGraph
Studio's *frontend* patterns surfaced: an aggregate dashboard/landing page (`GET /api/stats`,
new but schema-free — small aggregate queries over the existing `runs`/`approvals` tables),
an expandable per-agent trace timeline on the run detail page (parses the same `ContextBus`
JSON blob client-side instead of showing it raw), and a tenant text-filter on the run list
(a full tenant *switcher* dropdown is still open — no `GET /api/tenants` endpoint yet, tracked
as the concrete remaining gap). Mounted at `/app` alongside the untouched v1 Jinja2 UI at `/`
— both serve off the same `/api/*` endpoints, so nothing that worked before changed behavior.
Full write-up, what got mounted where and why, and explicitly-excluded patterns (prompt
playground, LLM-judge scoring, drag-and-drop graph editor) in
[roadmap/implementation-plan.md § Phase B v1.5](../roadmap/implementation-plan.md#v15--reactvite-spa-frontend--built-2026-08-16).

Full specs for what these would eventually become: [agent-human-platform.md](../vision/components/agent-human-platform.md), [agent-monitoring-platform.md](../vision/components/agent-monitoring-platform.md).

**2026-08-23 — auth boundary built (phase-d/01 task 02).** The "binds `127.0.0.1` only, no
auth" line above and the 2026-08-16 entry's "tenant text-filter on the run list" are now
stale: `agent_monitoring/auth.py` adds `AGENT_MONITORING_AUTH_MODE=local` (default, unchanged
no-login behavior, still `127.0.0.1`-only) \| `hosted` (OIDC session cookie or bearer PAT
required on every `/api/*` route, plus `/`, `/runs/{id}`, `/approvals`, `/ui/approvals/*`).
The run-list tenant text-filter was removed (`RunList.tsx`, `api.ts`) — it let a caller name
another tenant's data via a query parameter, which the auth boundary now forbids outright; a
real org switcher is still open (task 03, tracked in
[11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md)). Full
detail: [phase-d-implementation-log.md](phase-d-implementation-log.md).

**2026-08-23 — sign-in, org & token screens built (phase-d/01 task 03), spec 01 now
complete.** The SPA now waits on `GET /api/me` before rendering anything and shows a sign-in
screen on 401 (`App.tsx`, `identity.tsx`); requests carry `credentials: "include"` and echo
the CSRF cookie back on state-changing calls (`api.ts`); `Nav.tsx` shows the signed-in org
and a sign-out control; a new `Settings.tsx` page (org rename, members/invites, connected
repos, API tokens — mint/copy-once/revoke) lives behind a **flat nav link**, not a
four-location shell — that shell is [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
job and hasn't been scheduled. Two small backend additions power it:
`GET /api/orgs/{org_id}/members` and `PATCH /api/orgs/{org_id}` (`list_org_members`,
`update_org_name` in both `db_sqlite.py`/`db_postgres.py`). The org switcher gap noted above
is still open — creating a second org from Settings does not let a session switch into it
(no switch mechanism exists yet; [phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
D4 owns that). The VS Code extension does not yet call the monitoring API at all, so "a
minted PAT authenticates the extension" is verified only at the backend-contract level
(mint/list/revoke, bearer auth accepts/rejects correctly) — the extension-side wiring is
[phase-d/07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md)'s job. Full
detail: [phase-d-implementation-log.md](phase-d-implementation-log.md).

**2026-08-23 — server-rendered UI retired; `POST /api/session/switch-org` added (phase-d/04
task 01).** Every line above describing the v1 Jinja2 UI is now stale: `/`, `/runs/{id}`,
`/approvals`, `POST /ui/approvals/{id}/approve|reject`, and `agent_monitoring/templates/` are
deleted — the SPA at `/app` is the only web UI ([ADR 0021](../decisions/0021-retire-server-rendered-ui-spa-only.md)).
`GET /` now redirects to `/app`. The "org switcher gap" and "real org switcher is still open"
notes in the two entries above are closed: `identity.org_id` is baked into the session cookie
at mint time with no prior way to change it, so `POST /api/session/switch-org` (body
`{org_id}`) re-mints the cookie after checking `_require_org_membership` — cookie sessions
only, a bearer PAT stays fixed to the org it was minted for (matches phase-d/07's model), and
`local` mode has nothing to switch. The frontend half — org-scoped `/orgs/:orgId/...` routes,
the four-location nav, and the switcher control — is
[phase-d/04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)
task 02, not yet built. Full detail: [phase-d-implementation-log.md](phase-d-implementation-log.md).

**2026-08-24 — onboarding checklist built (phase-d/06 task 01, complete).** Connecting a repo in
Settings now pairs with an "Onboard"/"Re-index" trigger and a live checklist: `POST
/api/orgs/{org_id}/repos/{repo_id}/onboard` enqueues `agent-cli onboard-repo` as a job (Orchestrator
v1); `GET .../onboarding` reports each step (`repo_reachable`, `map_built`, `product_rules`,
`docs_bridge`) independently, not all-or-nothing, from a new `repo_connections.onboarding_state`
JSON column (migration `0006`). Missing product rules never blocks — the checklist offers `POST
.../product-rules {action: "template"|"skip"}`; a starter file persists in the new
`product_rules_override` column and is written into the *next* ephemeral clone before map
generation (there's no durable clone to write into now, per D1/D2). `agent_core/agents/onboarding.py::RepoOnboarder`
now also runs `docs_bridge.build_index()` against the ephemeral clone automatically — the "docs
bridge built as part of onboarding" gap this spec named is closed. `Settings.tsx::OnboardingPanel`
is the UI, polling every 2s while a job is running. Not built by this session: the Feature Dossier/
ratification flow (`tasks/02`) and staleness detection / webhook-triggered re-index (Implementation
Plan step 9). A **pre-existing, unrelated** thread-safety issue was surfaced (not fixed): concurrent
requests in the same `agent-cli serve` process can race inside `alembic`'s `EnvironmentContext`
during `db_sqlite.py::init_db()`'s per-connection `upgrade(cfg, "head")`, occasionally 500ing —
reproduced against the existing `GET /api/orgs/{id}/members` route too, so it predates this task.
Full detail: [phase-d-implementation-log.md](phase-d-implementation-log.md).

**2026-08-24 — Feature Dossier backend built (phase-d/06 task 02, Steps 1–6 of 10; UI/webhook/
staleness still open).** `POST /api/orgs/{org_id}/repos/{repo_id}/dossiers` opens a dossier (new
`dossiers` table, migration `0007`) and enqueues `agent-cli open-dossier` — an ephemeral-clone job
that always drafts sections 01/03/12 via the deterministic Product Understanding agent and, when a
PR is given, evidences section 11 via Change Impact/Incident Learning (the same sequence
`cmd_impact` already runs). Section 10 (Feature Build test-run evidence) is never re-run: it's
looked up from an existing successful `build` run matching the PR number. Three new persona-labeled
`approvals` gate types ratify sections 01 (`feature_scope`/Business Stakeholder, opened again as the
closing go/no-go once every other section is ratified), 03 (`feature_spec`/Product Manager), and 10
(`test_coverage`/QA-Test Owner); sections 11 (Tech Lead) and 12 (Domain Expert) ratify as a plain
status flip via `POST /api/dossiers/{id}/sections/{11,12}/ratify` — a design decision confirmed with
the user this session, since the task's Before-you-start block named only 3 new `approvals` types.
Access is persona-claim-gated (`POST /api/dossiers/{id}/claim`, `GET /api/dossiers/{id}`) per
[ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) —
an unclaimed persona gets `403`; grep confirms no other route checks `persona` (R3 holds everywhere
else). A real bug was found and fixed during verification: the closing `feature_scope` approval
could be resolved before the opening one, incorrectly closing the dossier without ratifying section
01. Not built this session: the dossier/ratification UI, webhook-triggered re-index, staleness
indicator, and next-steps handoffs (Steps 7–10). The **same pre-existing** `db_sqlite.py::init_db()`
concurrency bug noted above was re-encountered running the job through the real HTTP job queue (not
fixed — not this task's seam). Full detail: [phase-d-implementation-log.md](phase-d-implementation-log.md).

**2026-08-24 — Feature Dossier UI, webhook re-index, staleness, handoffs built (phase-d/06 task 02,
Steps 7–10, spec complete).** `frontend/src/pages/Dossier.tsx` (`/app/orgs/:orgId/dossiers/:dossierId`,
opened from Settings' new "Open Dossier" repo action) renders the five sections, lets a member claim
a persona slot and approve/reject the three `approvals`-backed gates or ratify sections 11/12
directly, and shows Step 10's next-steps handoffs once the dossier closes — a working invite link
into Settings, and honest "not yet available" text for the VS Code extension (spec 07) and Slack
(spec 08), since neither is built. `GitHubWebhookHandler` (`cloud_deployment/agent_serverless/
adapters/azure_functions.py`, shared by all three cloud adapters) gained a push-event branch:
`action is None` + `commits`/`ref` present is now recognized as a push, matched against
`repo_connections.remote_url` across every org (`db.find_repo_connections_by_remote_url` — a push
carries no org_id), and enqueues the same `onboard-repo` job `POST /api/orgs/{id}/repos/{repo_id}
/reindex` triggers manually. Two new nullable columns on `repo_connections` (migration
`0008_reindex_staleness`) — `last_push_seen_at` (stamped by the webhook branch) and
`last_reindexed_at` (stamped by `cmd_onboard_repo` on success) — drive a computed `stale` boolean on
`GET .../onboarding` (push seen, no newer completed reindex), surfaced in `Settings.tsx`'s onboarding
panel alongside a last-reindexed timestamp; no new scoring mechanism, per D6/this task's own
instruction. Verified live: a signed synthetic push payload through `GitHubWebhookHandler
.handle_request` matched a seeded connection and enqueued a real job; `POST .../reindex` and the
`stale` flag's transitions verified separately via `TestClient`; the dossier UI's exact API sequence
(open → claim → approve → sections update → claim → ratify) verified live against the real routes,
and `npx tsc --noEmit` / `npm run build` both clean — not click-tested in a real browser (no way to
drive one in this environment). `uv run pytest`: 77 passed, unchanged. **This closes phase-d/06** —
both task files, all ten Implementation Plan steps, done and verified. Full detail:
[phase-d-implementation-log.md](phase-d-implementation-log.md).

### `agent-cli serve` boot race fixed (2026-08-26)

`GET /api/me` was intermittently 500ing right after boot — traced to `agent_monitoring/db_sqlite.py`
/`db_postgres.py`'s `init_db` running Alembic with no lock, so `JobWorkerPool`, `DigestScheduler`,
`SchedulerLoop`, and the first request thread (all started by `create_app`'s `lifespan`) could call it
concurrently and race the same DB file. Fixed with a `threading.Lock` per backend module serializing
`init_db` (no signature change, both backends mirrored) — see
[ADR 0025](../decisions/0025-init-db-serializes-alembic-with-a-process-lock.md) for the full
reasoning, including why a boot-time-only migration step was rejected. Verified by starting
`agent-cli serve` against 5 separate fresh SQLite databases (the scenario most likely to trigger the
race, since all 13 migrations run from empty) — every boot logged clean, `GET /api/me` returned 200
each time, no `duplicate column name` or Alembic `KeyError`. `uv run pytest` stayed at 122 passed (no
tests added, K7). This directly unblocks [phase-d/05](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md)'s
deferred live-browser verification — the server is now reliably reachable; what's left is that this
environment still can't drive an actual browser, a separate and narrower gap. Full detail:
[phase-d-implementation-log.md](phase-d-implementation-log.md).

### `agent-cli serve` lock must cover connect, not only Alembic (2026-08-26)

The ADR 0025 lock around `init_db` was not enough: lifespan threads still `sqlite3.connect`
before waiting, so idle handles sat on the file during `0003`'s SQLite DDL. Observed:
`duplicate column name: tenant_id` and overlapping `Running upgrade 0002 → 0003` from
`agent-platform-scheduler` and `agent-platform-digest-scheduler`. Fix: `RLock` held across
connect+migrate in `get_connection` (sqlite and postgres). A DB left half-migrated must be
deleted (`data/agent_monitoring.db`) before the next serve — SQLite DDL is not rolled back.
See [ADR 0025](../decisions/0025-init-db-serializes-alembic-with-a-process-lock.md) amendment.

**2026-08-26 — SPA visual redesign: dark-first design system + sidebar shell (direct
product-owner request, `/tech-change` — not a scheduled spec).** phase-d/04 spec row 9
declared visual design out of scope for Phase D; the owner pulled it forward, so that row is
annotated and the change is recorded here. No route, contract, or API shape moved — this is
presentation only. What changed in `agent_monitoring/frontend/`: `src/index.css` rewritten as
a token-based dark-first design system (CSS variables, light theme via `prefers-color-scheme`,
responsive collapsing sidebar); `Nav.tsx` is now a left sidebar (brand mark, ⌘K search
trigger, the same five locations with icons, org switcher + sign-out in the footer);
`App.tsx` wraps content in `app-main`/`page` and a new `ToastProvider`; the sign-in screen is
a branded card ("Agent Platform", `index.html` title updated). New modules: `src/format.ts`
(`relativeTime`/`formatDateTime`/`formatDuration`), `src/components/ui.tsx` (`PageHeader`,
`SkeletonRows`), `src/components/Toast.tsx`, `src/components/ConfirmDialog.tsx` (replaces the
native `confirm()` on job cancel). All eight pages + `CommandPalette` restyled onto the
system (status-dot badges, icon pipeline stages, styled tables/forms/toggles, skeleton
loading, empty states with icons, toasts for action feedback). One new dependency:
`lucide-react` (icons). Verified: `npm run build` (tsc) clean; `uv run pytest` 122 passed;
live-browser pass over Activity, Inbox, Agents, Settings, Run Detail, Sessions, the ⌘K
palette, the cancel dialog, and light mode — which also closes the "live-browser unverified"
note in [map/05-surface-map.md](../constitution/product/map/05-surface-map.md) (scroll-restore
re-verified by code path only).

**2026-08-26 (later session) — SPA rebranded to VyomGrid; dark is now the default, light is
opt-in.** The redesign's tokens are re-based on the vyomgrid.com brand: canvas `#05060b`,
text `#e8eaf2`/`#9aa3b8`/`#6b7387`, accent cyan `#38e1ff` with violet `#7c6cff` and the
site's 100° gradient on the brand mark and sign-in title; accent-fill buttons (`.btn-primary`,
`.nav-badge`, `.sign-in-button`) now take dark text (`--accent-contrast`) since cyan doesn't
carry white. The product name in the UI is **VyomGrid** (sidebar brand, sign-in card,
`index.html` title) — "Agent Platform" is retired as the display name. **Dark is no longer
`prefers-color-scheme`-driven**: the media query is replaced by `:root[data-theme="light"]`,
so Chrome users who saw an unwanted light UI now get dark by default; a Sun/Moon toggle in
the sidebar footer opts into light, persisted in `localStorage` (`vyomgrid-theme`) and
applied pre-render in `main.tsx`. Real-estate pass: `.page` widened from 1080px to 1440px
with tighter padding (28/32/56). Verified: `npm run build` clean, `uv run pytest` 122 passed,
live-browser check of dark default, toggle round-trip with persistence, and both themes at
1600px.

**2026-08-26 (later session) — brand mark swapped to a geometric V.** The robot-in-a-gradient
square is replaced by Lucide's [`ChevronsDown`](https://lucide.dev/icons/chevrons-down)
(already a dependency; overlapping V strokes, closest public match to a light-trail V
without using a custom raster). Rendered white on `#05060b` via `BrandMark` in
`components/ui.tsx`, used in the sidebar and the sign-in card. The 100° gradient remains
on the sign-in title only.

**2026-08-26 (later session) — `GET /healthz` added for deploy-platform health probes.**
`agent_monitoring/api.py` gets a plain `{"status": "ok"}` route with no auth or DB
dependency, added ahead of the Azure App Service deployment plan (`app.vyomgrid.com`):
`/` 302-redirects to `/app` and 404s if the SPA isn't built, which a probe target can't use.
Verified: `uv run pytest` 122 passed (unchanged from baseline).

**2026-08-26 (later session) — hosted dashboard deployed to `app.vyomgrid.com`.** Full
details in [architecture/07-deployment-view.md § Hosted](../architecture/07-deployment-view.md)
(infra, Key Vault secret names/purposes, DNS, cost). Summary: Azure App Service (B1, container,
`rg-vyomgrid-prod`/`centralindia`), Entra ID OIDC app registered, GitHub Actions deploys on
push to `main` via OIDC (no stored Azure secret), custom domain + managed TLS cert bound.
Verified: container built and run locally (Alembic migrations applied, `/healthz` → 200)
before first cloud deploy; first GitHub Actions run completed successfully; DNS resolves
(`app.vyomgrid.com` CNAME + `asuid.app` TXT verified). Not yet verified: OIDC login round-trip
against the live domain, SQLite persistence across a restart on the real deployment (both
pending TLS cert issuance finishing).

**2026-08-26 (later session) — hosted dashboard end-to-end verified; one real bug found and
fixed, one traced and left open.** Live checks against `app.vyomgrid.com`: OIDC login
round-trip clean (landed signed in, org data visible); session/data survived
`az webapp restart` (confirms `/home/data/agent_monitoring.db` persistence); logout clears
the session (`/api/me` 401s after); `vyomgrid.com` marketing site unaffected; last 3
"Deploy dashboard" GitHub Actions runs green.

CSRF-protected write (`POST /api/tokens`) failed live with `403
{"detail":"CSRF token missing or invalid"}`. Traced: the session and `agent_platform_csrf`
cookies were both valid and matching (JWT `csrf` claim == cookie value), the cookie was
present, non-`HttpOnly`, and sent with the request — but the browser-observed request had
no `X-CSRF-Token` header. Downloaded the live-served bundle
(`/app/assets/index-By4k1jtg.js`) and diffed it byte-for-byte against the repo's built
`frontend/dist/` — **identical** — so `frontend/src/api.ts`'s cookie-read/header-attach
logic is not the cause; this looks like browser-side state (extension, stale tab, or a
DevTools "provisional headers" artifact) rather than a code defect, and needs a fresh
hard-refreshed/incognito repro to pin down further.

Separately, and fixed this session: `frontend/src/components/ErrorState.tsx` rendered
*every* 403 as "You're signed in, but not a member of this organization," which is what
sent the CSRF failure above through a misleading UI message in the first place — a 403
from `_check_csrf` (`agent_monitoring/api.py`) is a different failure than org-membership
denial and shares only the status code. `ErrorState` now shows the CSRF detail message
when `error.message` matches `/csrf/i`, leaving the org-membership message as the default
for other 403s. Verified: `uv run pytest` 122 passed (frontend has no test suite to run
here — verify visually on next login).

**2026-08-26 (later session) — request telemetry wired in; debug-capture mode added; the
CSRF root cause is still not confirmed.** The prior session's dead end — App Insights
provisioned but inert, zero rows in `AppRequests` — is fixed:
`agent_monitoring/telemetry.py` (new module) adds `configure_azure_monitor`, wiring
`azure-monitor-opentelemetry` (the current Microsoft-recommended SDK) into `create_app`
whenever `APPLICATIONINSIGHTS_CONNECTION_STRING` is set; a no-op everywhere else. New
dependency in the `monitoring` extra ([ADR 0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md) —
seam-adjacent, K2). The same module adds `configure_debug_capture`: a
`AGENT_MONITORING_DEBUG_CAPTURE`-gated `@app.middleware("http")` handler that logs every
request's method, path, and headers (Cookie/Authorization redacted, everything else
including `X-CSRF-Token` logged verbatim) — off by default, meant only for the live-repro
window that step 3 below still needs. Verified: `uv sync --extra dev --extra monitoring`
installed the new dependency tree cleanly; `uv run pytest` 122 passed, unchanged baseline;
manual `TestClient` smoke test confirmed the debug-capture middleware logs headers with
`cookie` redacted and `x-csrf-token` shown in plain text.

**Not done this session — this is deliberate, not an oversight:** the CSRF failure itself
is still unresolved. Wiring the instrumentation was the whole scope; using it (redeploy,
turn `AGENT_MONITORING_DEBUG_CAPTURE` on, have a human reproduce the `POST /api/tokens`
403 live, then read the captured request from Application Insights or the debug log) is
the next session's job. Do not guess at the root cause without that captured evidence —
last session's byte-identical bundle diff already ruled out `frontend/src/api.ts` being
visibly wrong, but did not rule out browser-side state, so the header capture is what
actually settles it either way.

**2026-08-26 (later session) — commit `a97ee12` deployed to app.vyomgrid.com; Azure Monitor
telemetry confirmed live.** Push to `main` auto-triggered `Deploy dashboard`
(run `32912489088`): image built, pushed to GHCR, App Service repointed at
`ghcr.io/mikhil1990/agent-monitoring-dashboard:a97ee1222b0eaa1c21dd541e4021e892034b85bc`,
restarted — all green, `GET /healthz` → 200 post-restart. Verified telemetry is actually
flowing (not just wired): queried the `vyomgrid-dashboard-logs` workspace's `AppRequests`
table directly and saw real rows within ~90s of hitting the live site — `/healthz`, `/app`,
`/`, and Azure's own `robots933456.txt` probe, with correct URLs and result codes. This
closes the gap the session that added [ADR 0027](../decisions/0027-azure-monitor-opentelemetry-for-hosted-request-telemetry.md)
left unverified in production. `AGENT_MONITORING_DEBUG_CAPTURE` was **not** turned on this
session — it's still off in the live app setting, waiting for a deliberate live-repro
session per the plan above.

Incidentally noticed while tailing container logs: `agent_monitoring/db_sqlite.py`'s
Alembic `get_connection()` check is firing roughly once every 1.3s continuously (not just
at boot), well outside anything this session touched — worth a look separately, since
it's unrelated to the ADR 0025/lock fix already recorded above and predates this session's
changes.

**2026-08-26 (later session) — dashboard "page stuck" stalls, the once-a-second Alembic
re-run, and the CSRF 403 all root-caused and fixed.** [ADR 0028](../decisions/0028-migrations-run-once-per-process-not-per-connection.md).
Three separate bugs, two of them the open items the entry above left standing.

1. **Alembic ran on every `get_connection()`, not once.** The entry above spotted this in
   the container logs (~1.3 s cadence) — it is `agent_core/orchestrator.py::_dispatch_loop`'s
   1 s job poll, which opens a fresh connection per poll, each paying a full
   `command.upgrade(cfg, "head")`. Measured at ~5.6 ms against ~0.03 µs for the query it
   guarded. `db_sqlite.py`/`db_postgres.py` now memoize the migrated path/DSN per process
   (double-checked under the existing ADR 0025 `RLock`): **warm `get_connection` 5.6 ms →
   0.05 ms, ~110×**, and the log spam stops. Verified a fresh process against a database
   deliberately built at revision `0002_identity_tables` still upgrades it to
   `0013_audit_reports`, so deploy-time migration is intact.
2. **The "page stuck" spinner had two causes, both fixed.** `GET /api/activity/stream`
   (SSE) and `GET /auth/callback` are `async def` but called blocking `db.get_connection`
   **directly on the asyncio event loop** — the stream doing so every 2.5 s *per open tab*,
   with `EventSource` auto-reconnecting so tabs accumulate. Blocking that loop stalls every
   request, including static assets and `/healthz`. Both now use `asyncio.to_thread`. And
   `frontend/src/api.ts` used bare `fetch`, which has **no default timeout**, so `App.tsx`'s
   boot `fetchMe()` could hang forever behind its `<Loading />` with no error and no retry;
   it now uses a 20 s `AbortSignal.timeout` that surfaces as the existing `ErrorState`.
3. **The `POST /api/tokens` CSRF 403 is solved — it *was* `frontend/src/api.ts`.** The
   previous entry recorded it unresolved and noted a byte-identical bundle diff had "ruled
   out `api.ts` being visibly wrong". It had not: `request()` built `headers` (Accept +
   `X-CSRF-Token`), then passed `{ credentials, headers, ...init }` — spreading `init`
   **last**, so `init.headers` overwrote the merged object and dropped both. Any
   state-changing call that passes a `Content-Type` therefore sent *only* `Content-Type`,
   and `_check_csrf` 403'd it. That is **13 of the 25** state-changing calls; the other 12
   pass no `headers` (so nothing overwrote them) or use the FormData `csrf_token` field —
   which is exactly why approvals worked while token creation did not. Fixed by spreading
   `...init` first. Proven directly: with the old ordering the object sent
   `{"Content-Type":"application/json"}`, with the fix
   `{"Accept":...,"Content-Type":...,"X-CSRF-Token":"tok"}`.

Also set `PRAGMA busy_timeout = 30000` on SQLite connections — the hosted file lives on
App Service's `/home`, i.e. Azure Files over SMB, where lock handoffs are far slower than
the driver's 5 s default allows. **WAL was deliberately not enabled**: it needs a
shared-memory `-shm` file SQLite cannot mmap on an SMB mount, so it would break the hosted
deployment rather than help it.

Verified: `uv run pytest` **122 passed**, unchanged from the pre-change baseline; `tsc
--noEmit` clean; `npm run build` clean. Live uvicorn smoke test with 4 concurrent SSE
streams open — `/api/me` median 2.6 ms, max 4.8 ms, SSE emitting keep-alives normally.

**Not verified — stated plainly:** none of this has been exercised against the live
`app.vyomgrid.com` deployment; it is not deployed and not committed. The CSRF fix is proven
at the level of the object `request()` builds, **not** by a live browser reproducing
`POST /api/tokens` and now getting a 200 — that live confirmation is still owed, and
`AGENT_MONITORING_DEBUG_CAPTURE` remains off. The event-loop fix's benefit was demonstrated
on a synthetic server with storage latency simulated at 300 ms (old: 26.8 ms tail latency
vs new: 5.5 ms); the synthetic clients did not fully drain their streams, so that
understates the real effect rather than proving its magnitude on Azure Files.

**2026-08-26 (later session) — cold-load performance: compression, caching, code-splitting,
HTTP/2.** The stalls fixed in the entry above are confirmed gone on the live deployment, but
first load was still slow. Measured `app.vyomgrid.com` rather than guessing: server time was
never the problem (`/app` TTFB 170 ms, `/api/me` 278 ms, `alwaysOn` already `true`, so no cold
start). The cost was bytes and round trips.

- **Nothing was compressed.** No `Content-Encoding` on any response — the bundle shipped
  **242 KB raw**. Added `GZipMiddleware(minimum_size=500)`. Verified: 203,894 → 64,636 bytes
  on the wire (3.15×). **SSE checked explicitly** because Starlette's gzip responder can buffer
  a streaming response: `/api/activity/stream` delivers byte-identically with and without
  `Accept-Encoding: gzip` (4 keep-alives / 56 bytes in 9 s both ways), so `text/event-stream`
  is not affected.
- **Hashed assets had no `Cache-Control`.** Vite content-hashes every filename, so those bytes
  can never change, yet only an ETag was sent — every reload paid a revalidation round trip per
  asset. `/app/assets` now serves `public, max-age=31536000, immutable`, and `index.html` gets an
  explicit `no-cache` (it names the current bundle, so caching it would pin the browser to a
  bundle the next deploy deletes).
- **Every route was eagerly imported**, so a cold load parsed Settings, Dossier and Session
  Detail before painting anything. All routes are now `React.lazy` behind one `Suspense`;
  Activity stays eager because lazy-loading the landing route only moves the waterfall.
  Initial chunk 242.10 KB → 203.87 KB, with 8 route chunks split out (0.75–16 KB each).
- **`/api/me` was serial with the bundle download.** Nothing renders until it resolves
  (`App.tsx` gates on it), and it could only start after the bundle parsed. `index.html` now
  starts the request inline at parse time and `fetchMe()` adopts the in-flight response; it
  falls back to a normal request when absent, and races the same 20 s timeout so a hung preload
  cannot re-create the infinite spinner.
- **The site negotiated HTTP/1.1** — `http20Enabled` is off by default on App Service. Set to
  `true` in `infra/dashboard/main.bicep`. This matters more than usual here: the SSE stream is
  held open for the life of the tab and permanently occupies one of HTTP/1.1's six connections
  per host.

Net on the cold-load critical path: ~267 KB uncompressed (html + JS + CSS) → ~71 KB compressed,
with identity resolution overlapping the download instead of following it. Repeat visits skip
the asset round trips entirely.

Verified: `uv run pytest` **122 passed** (unchanged); `tsc --noEmit` clean; `npm run build`
clean; `az bicep build` clean; gzip, both `Cache-Control` headers and the inline preload all
confirmed on a live local uvicorn server.

**Not verified:** none of this is deployed or committed. The numbers above are wire bytes and
local server measurements — **no real-browser cold-load timing** (Lighthouse/devtools against
`app.vyomgrid.com`) was taken before or after, so the end-to-end improvement is inferred from
transfer size and round trips, not measured as perceived load time. The `/api/me` preload's
adoption path in particular is proven only by type-check and code reading, not by a browser run.
`http20Enabled` takes effect on the next `main.bicep` deploy; setting it on the existing site
also needs that deploy (or an `az webapp config set --http20-enabled true`).

**2026-08-29 — `local` auth mode deleted (phase-b/12 task 01).** Every entry above that
describes `AGENT_MONITORING_AUTH_MODE=local` as the default no-login mode is now stale: the
`local` value is gone. `agent_monitoring/auth.py::load_auth_config` requires OIDC issuer/client
id/secret and a ≥32-byte session secret **unconditionally** and refuses to boot without them;
`Identity.auth_source` is now `"cookie" | "bearer"` only; `GET /api/me` no longer returns an
`auth_mode` key and the SPA (`types.ts`, `Nav.tsx`, `Settings.tsx`, `App.tsx`) no longer reads
it — org rename is always available to a signed-in user. `get_identity` / `require_csrf_header`
are now module-level in `api.py` (the test suite injects a synthetic `Identity` via
`app.dependency_overrides`; the auth boundary itself is covered by `tests/agent_monitoring/test_auth_boundary.py`,
which mints a real PAT). Fail-closed per [ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md):
a DB error while verifying a credential returns `503`, never a resolved identity. `app.vyomgrid.com`
is unchanged — the live cutover to Auth0 is tasks 02–03. Test count 122 → 126. Full detail:
[phase-b-implementation-log.md](phase-b-implementation-log.md).

**2026-08-29 — `app.vyomgrid.com` cut over to Auth0 (phase-b/12 task 03, P1 complete).** The live
site now has no anonymous path: `GET /api/me` and `GET /api/runs` with no credential → `401`, the SPA
renders its sign-in screen, and `/auth/login` 302-redirects to the Auth0 `vyomgrid-prod` app. The
inert `AGENT_MONITORING_AUTH_MODE` App Service setting was removed. The `tenant_id="local"` history
backfill (VD8) was a no-op — the prod DB had zero rows in every tenant-scoped table. No code changed;
test count still 126. Detail: [phase-b-implementation-log.md](phase-b-implementation-log.md),
[deployment.md](deployment.md).

**2026-08-29 — native skill runs now reach run history (phase-b/13, unit P2 complete).** New
`POST /api/runs` ingest endpoint (`agent_monitoring/api.py`) — bearer-PAT authenticated, takes a
terminal run record and **server-stamps `initiated_by` (token owner) and `tenant_id` (token org)**;
the body may not carry them. `agent-cli report-run` (`agent_core/cli.py` +
`agent_core/hosted_client.py`, stdlib `urllib` only) posts to `AGENT_PLATFORM_API_URL` with
`AGENT_PLATFORM_PAT`; on any failure it appends to `~/.agent-platform/spool/runs.jsonl` and exits `0`,
flushing the spool oldest-first on the next call. All four native SKILL.md files
(`change-impact`/`code-correction`/`feature-build`/`incident-learning`) end with a "report the run"
step; plugin `0.4.0` → `0.5.0`. A native run appears in `GET /api/runs` with
`deployment_model="native"` — verified end to end against a live local `agent-cli serve` with a real
minted PAT. Cost/token/prompt-version capture for native runs stays deferred to phase-b/11 / P6. Test
count unchanged (126; no `agent_monitoring` test-suite change — K7). Detail:
[phase-b-implementation-log.md](phase-b-implementation-log.md).
