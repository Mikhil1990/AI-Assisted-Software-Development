# Workflow 03 — Four end-to-end workflows to test the agents

Written 2026-09-19 as the test plan for running the agents for real. It composes the agents into
four journeys. It does not restate the gate-by-gate sequence — that is
[02-persona-work-cycle.md](02-persona-work-cycle.md); this page says **which agent does what in
each journey, what is built, and where a journey has a gap.**

**Legend:** ✅ built · ⚠️ partial · 🔵 decided-not-built · ⬜ no decision yet (needs an answer before it can be tested).

## 1. What each agent is for

| Agent | One-line job | Writes code? |
|---|---|---|
| Product Understanding | Reads the repo, builds the map/brain everyone else uses | No |
| Change Impact | Given a diff, says what it can break | No |
| Incident Learning | Given changed files, finds past incidents that touched them — the server-side incident log (`incident_records`, [phase-b/48](../../constitution/specs/phase-b/48-incidents-versus-known-noise/spec-plan.md)) plus legacy `incidents/*.md` | No |
| Feature Planning | Feature request → spec + task file (asks ≤ 2–3 questions). **Plans only.** | No |
| Feature Build | Approved task file → code + tests → self-check → draft PR. **Builds only.** | Yes (developer's Claude Code) |
| Code Correction | A flagged diff/incident → a safeguard patch as a PR | Yes (developer's Claude Code) |
| Audit | Whole-repo scan for documented promises the code does not keep → ranked findings a human turns into work by hand ([ADR 0171](../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)) | No |
| Infrastructure / DevOps / SRE | Read the customer's cloud and pipelines and answer; an answer's suggestion is text only — the `cloud_change` proposal gate stays ([ADR 0175](../../decisions/0175-the-cloud-change-revert-is-dropped-the-cloud-change-proposal-gate-stays.md)) | No — never applies |

**Planning vs build:** planning ends at an approved spec; build starts only from a signed
`feature_spec` packet (it fails closed without one). Incident Learning is not a planner — it is a
lookup that other agents call.

**Deployment (built 2026-09-19, [ADR 0173](../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)):** no agent deploys, and our servers never merge
(ADR 0149/0152). Two pieces:
- **A "How it is deployed" write-up (baseline section 07)** is written by code, not typed by the
  owner: the Product tab's **Read the cloud** button runs `agent-cli infra-audit --report-baseline`
  (unit R20), which reads the connected cloud and CI through the stored grants and posts §07 — one
  per org's product, findings as the source. A read that fails posts nothing.
- **A "Check deployment" button on the Activity page** (`CheckDeployment.tsx`, shown on the row of a
  succeeded build-with-PR). After the PR is approved and merged, the human presses it; it reads the
  stored pipeline-status findings for that run (`deploy_check_eligible` →
  `enqueue_pipeline_status_job`) and shows passed, failed, still running or no run found. The
  platform does not detect the merge; pressing at the right time is the human's job.
- View only: no `cloud_change` approval, no re-run proposal. On a failure the answer may suggest a next
  step as plain text; nothing is queued or triggered.

**Automatic vs manual (decided 2026-09-19):** keep every hand-off between workflows manual, so
nothing can loop. Audit findings, work requests and incident files are all human-triggered.

## 2. Workflow A — Feature: request → code → deploy

| # | Step | Agent / actor | Status |
|---|---|---|---|
| A1 | Raise a work request, kind `feature`, in the app (no repo picked; zero connected repos still submits — ADR 0176) | Any org member | ✅ |
| A2 | Open dossier product-scoped (nothing cloned without a PR); look up past incidents — **Incident Learning (and Change Impact) run only when a PR url was given** (doc 02 row 2; no PR ⇒ sections 11/10 `waiting_for_pr`) | Product Understanding + Incident Learning (our servers) | ✅ |
| A3 | Intake gate, then persona gates as ratified | Humans in the app | ✅ |
| A4 | Plan → spec packet → Tech Lead marks ready | Feature Planning (our servers) | ✅ |
| A5 | Developer picks up ready work (`agent-cli ready-work`) | Developer + PAT | ✅ |
| A6 | Write code + tests, self-check, draft PR | Feature Build (developer's Claude Code) | ✅ |
| A7 | Merge gate (`feature_build_pr`) | Tech Lead | ✅ records the decision only |
| A8 | Human merges after approval, then presses "Check deployment" on the Activity page; DevOps reads the pipeline run for that commit | Human + DevOps | ✅ built ([ADR 0173](../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md): the button reads the stored findings; §07 is posted by `infra-audit --report-baseline`) |
| A9 | Close, digest, experience entry | Humans + session digest | ✅ |

**Test signal:** a dossier reaches close; a draft PR exists; runs appear in `GET /api/runs`.

## 3. Workflow B — Bug report: audit → fix → deploy

| # | Step | Agent / actor | Status |
|---|---|---|---|
| B1 | Raise a request, kind `bug` (or `hotfix`) | Any member | ✅ |
| B2 | Whole-repo audit to find related gaps | Audit | ✅ hosted, multi-repo: `POST …/products/{id}/audit` enqueues **one audit job per connected repo**; `agent-cli audit --repo-connection-id` reads that connection's **per-run clone**, never `/app` ([phase-b/46](../../constitution/specs/phase-b/46-whole-repo-audit-critical-promises/spec-plan.md), [ADR 0171](../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)) |
| B3 | Repo understanding + past incidents on the touched files; impact of the fix | Product Understanding, Incident Learning, Change Impact | ✅ |
| B4 | Plan the fix as a spec, then code it | Feature Planning → Feature Build (same as A4–A7) | ✅ |
| B5 | Safeguard patch (e.g. a regression test) for a finding a human picks | Code Correction | ✅ manual by decision — **nothing connects a Change Impact incident citation to a run**; the citation is text in a report, and a human decides Code Correction runs at all (every hand-off stays manual, §1) |
| B6 | Same merge + "Check deployment" as A8 | Human + DevOps | ✅ as A8 |

Audit here means the whole-repo Audit agent (decided 2026-09-19). Findings are captured by hand.

## 4. Workflow C — Full audit → find gaps → fill each gap

| # | Step | Agent / actor | Status |
|---|---|---|---|
| C1 | Run the whole-repo audit: critical gaps only — **promises in ADRs/specs the code does not keep** ([ADR 0171](../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)) | Audit | ✅ built 2026-09-19 ([phase-b/46](../../constitution/specs/phase-b/46-whole-repo-audit-critical-promises/spec-plan.md)) |
| C2 | Human reviews findings, picks which are real gaps | Human | ✅ |
| C3 | Turn each chosen gap into a work request | Human, by hand | ✅ manual by decision |
| C4 | Run Workflow A for each request | as A | ✅ |

C3 stays manual (decided 2026-09-19); the audit runs per connected repo against a per-run clone (see B2).

## 5. Workflow D — Cloud logs → bug → fix

| # | Step | Agent / actor | Status |
|---|---|---|---|
| D1 | Read the logs (App Insights / CloudWatch / GCP / Supabase) | Observability connectors (A6), read-only | ✅ |
| D2 | Automatic trigger when an alert fires | Inbound alert route (A2) | not wanted — a human raises it (decided 2026-09-19) |
| D3 | Raise a request, kind `incident`, from what D1 shows | Human, by hand | ✅ |
| D4 | Record the incident so it is remembered: press **Record incident** in the app — it lands in the server-side `incident_records` table, never machine-written ([phase-b/48](../../constitution/specs/phase-b/48-incidents-versus-known-noise/spec-plan.md), [ADR 0174](../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md)) | Incident Learning input; postmortem enrichment (unit A8, not step A8) | ✅ recording and enrichment both built. The legacy `incidents/*.md` path still exists per repo; an incident spanning two repos has no defined file home ([ADR 0136](../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)) — app-recorded incidents are product-scoped and avoid that |
| D5 | Fix it | Workflow B from B3 | ✅ |

A human starts D3. For our own hosted app, `agent-cli logdigest` (see
CLAUDE.md §6) reads the same App Insights logs.

## 6. What must be true before any workflow is tested

1. `agent-cli doctor` is all-OK: `AGENT_PLATFORM_PAT` set, app reachable, `codebase-memory-mcp` on PATH.
2. The repo is onboarded (a connection exists and the brain is built).
3. The agents needed are switched On in the app's Agents page (an admin does this).
4. For Workflow A/B code steps: the plugin is installed and matches the package tag (see the
   release-pin note in `docs/status/plugin-packaging.md`).
5. For Infrastructure/DevOps/SRE: a cloud grant is set up in Settings (R12).

## 7. Suggested test order

Workflow A first — it exercises the most agents and B, C and D reuse its steps. Then B (adds Change
Impact and Code Correction), then D, then C last (it is A repeated once per chosen gap).

## 8. What has to be built first

`temp-backlog.md` was deleted on 2026-09-20 (v0.6.13). Where its four items ended:

- **Whole-repo audit report** — built ([phase-b/46](../../constitution/specs/phase-b/46-whole-repo-audit-critical-promises/spec-plan.md), [ADR 0171](../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md)).
- **"How it is deployed" write-up + "Check deployment" button** — built ([ADR 0173](../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)).
- **Server-kept incident log** — built ([phase-b/48](../../constitution/specs/phase-b/48-incidents-versus-known-noise/spec-plan.md), [ADR 0174](../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md)); not verified in a browser yet — see the spec's Status line.
- **Cloud-change revert** — dropped 2026-09-20 ([ADR 0175](../../decisions/0175-the-cloud-change-revert-is-dropped-the-cloud-change-proposal-gate-stays.md)): the `cloud_change` gate stays as built; nothing to do.
