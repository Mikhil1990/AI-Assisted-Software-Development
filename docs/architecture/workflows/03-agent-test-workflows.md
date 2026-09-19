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
| Incident Learning | Given changed files, finds past incidents (`incidents/*.md`) that touched them | No |
| Feature Planning | Feature request → spec + task file (asks ≤ 2–3 questions). **Plans only.** | No |
| Feature Build | Approved task file → code + tests → self-check → draft PR. **Builds only.** | Yes (developer's Claude Code) |
| Code Correction | A flagged diff/incident → a safeguard patch as a PR | Yes (developer's Claude Code) |
| Audit | Whole-repo scan of architecture/compliance → ranked findings (gaps) | No |
| Infrastructure / DevOps / SRE | Read the customer's cloud and pipelines and answer; suggestions are text only (no approval gate, decided 2026-09-19) | No — never applies |

**Planning vs build:** planning ends at an approved spec; build starts only from a signed
`feature_spec` packet (it fails closed without one). Incident Learning is not a planner — it is a
lookup that other agents call.

**Deployment (decided 2026-09-19, not built):** no agent deploys, and our servers never merge
(ADR 0149/0152). Two pieces:
- **A "How it is deployed" write-up** (baseline section 07) that the owner fills in once per product,
  as a list of pipelines with guided questions (system, name, trigger, branch, environments, typical
  run time, who to ask). Every deployment check reads it.
- **A "Check deployment" button on the Activity page**, shown next to the code commit (the succeeded
  Feature Build run that opened a PR). After the PR is approved and merged, the human presses it; it
  reads the pipeline run for that commit through the cloud read access and shows passed, failed, still
  running or no run found. The platform does not detect the merge; pressing at the right time is the
  human's job.
- View only: no `cloud_change` approval, no re-run proposal. On a failure the answer may suggest a next
  step as plain text; nothing is queued or triggered.

**Automatic vs manual (decided 2026-09-19):** keep every hand-off between workflows manual, so
nothing can loop. Audit findings, work requests and incident files are all human-triggered.

## 2. Workflow A — Feature: request → code → deploy

| # | Step | Agent / actor | Status |
|---|---|---|---|
| A1 | Raise a work request, kind `feature`, in the app | Any org member | ✅ |
| A2 | Open dossier; understand repo, look up past incidents | Product Understanding + Incident Learning (our servers) | ✅ |
| A3 | Intake gate, then persona gates as ratified | Humans in the app | ✅ |
| A4 | Plan → spec packet → Tech Lead marks ready | Feature Planning (our servers) | ✅ |
| A5 | Developer picks up ready work (`agent-cli ready-work`) | Developer + PAT | ✅ |
| A6 | Write code + tests, self-check, draft PR | Feature Build (developer's Claude Code) | ✅ |
| A7 | Merge gate (`feature_build_pr`) | Tech Lead | ✅ records the decision only |
| A8 | Human merges after approval, then presses "Check deployment" on the Activity page; DevOps reads the pipeline run for that commit | Human + DevOps | ⬜ button and §07 write-up not built; `pipeline-audit` works from the CLI today |
| A9 | Close, digest, experience entry | Humans + session digest | ✅ |

**Test signal:** a dossier reaches close; a draft PR exists; runs appear in `GET /api/runs`.

## 3. Workflow B — Bug report: audit → fix → deploy

| # | Step | Agent / actor | Status |
|---|---|---|---|
| B1 | Raise a request, kind `bug` (or `hotfix`) | Any member | ✅ |
| B2 | Whole-repo audit to find related gaps | Audit | ⚠️ runs against `/app`, not a customer clone, when hosted (doc 01 row 4.8) — test it locally with `--repo-path` |
| B3 | Repo understanding + past incidents on the touched files; impact of the fix | Product Understanding, Incident Learning, Change Impact | ✅ |
| B4 | Plan the fix as a spec, then code it | Feature Planning → Feature Build (same as A4–A7) | ✅ |
| B5 | Safeguard patch (e.g. a regression test) when Change Impact cites an incident | Code Correction | ✅ |
| B6 | Same merge + "Check deployment" as A8 | Human + DevOps | ⬜ as A8 |

Audit here means the whole-repo Audit agent (decided 2026-09-19). Findings are captured by hand.

## 4. Workflow C — Full audit → find gaps → fill each gap

| # | Step | Agent / actor | Status |
|---|---|---|---|
| C1 | Run the whole-repo audit: critical gaps only — promises in ADRs/specs the code does not keep, and exposure risks | Audit | ⬜ today it checks one thing only (heavily depended-on files); see the backlog |
| C2 | Human reviews findings, picks which are real gaps | Human | ✅ |
| C3 | Turn each chosen gap into a work request | Human, by hand | ✅ manual by decision |
| C4 | Run Workflow A for each request | as A | ✅ |

C3 stays manual (decided 2026-09-19); the audit itself has the same hosted `/app` caveat as B2.

## 5. Workflow D — Cloud logs → bug → fix

| # | Step | Agent / actor | Status |
|---|---|---|---|
| D1 | Read the logs (App Insights / CloudWatch / GCP / Supabase) | Observability connectors (A6), read-only | ✅ |
| D2 | Automatic trigger when an alert fires | Inbound alert route (A2) | not wanted — a human raises it (decided 2026-09-19) |
| D3 | Raise a request, kind `incident`, from what D1 shows | Human, by hand | ✅ |
| D4 | Record the incident in `incidents/*.md` so it is remembered | Incident Learning input; postmortem enrichment (unit A8, not step A8) | ✅ enrichment; ⚠️ writing the file is manual |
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

See [temp-backlog.md](temp-backlog.md): the cloud-change revert, the whole-repo audit report, the "How it is deployed" write-up with the "Check deployment" button, and the server-kept incident log.
