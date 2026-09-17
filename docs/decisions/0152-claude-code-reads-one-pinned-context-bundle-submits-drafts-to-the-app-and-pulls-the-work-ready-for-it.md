# 0152. Claude Code reads one pinned context bundle, submits drafts to the app, and pulls the work that is ready for it

**Status:** Accepted (decision recorded; nothing built — unit R19, spec [phase-d/30](../constitution/specs/phase-d/30-r19-server-reads-claude-code-submits/spec-plan.md))
**Date:** 2026-09-17
**Closes:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)'s deferred items 1 (how Claude Code reads server-side context mid-task) and 2 (the app ↔ plugin communication contract).
**Upholds:** [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) (who may draft and who marks ready), [ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) (questions are routed approvals; no mid-run channel), [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) (a build needs a signed plan), [ADR 0107](0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §4 (the plugin never learns the work kind), [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) (run reporting stays fail-open), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) (sections are versioned by content hash).

**Raised by:** `deployment-model-workflow-audit-report.md` F6/F7/§3.3 and the R19 Mode A session.

## Context

Checked against code on 2026-09-17, not against the audit's summary:

- **Almost every read already exists and accepts a PAT**: `GET /api/orgs/{org}/repos/{repo}/repo-profile`, `GET /api/products/{id}/baseline[/{section}]`, `…/blocks`, `…/seams`, `…/seams/{key}/consumers`, `…/realizations`, `GET /api/dossiers/{id}`, `…/handoffs/{connection_id}`, `GET /api/packets[/{id}]`. `get_identity` accepts a cookie or a bearer PAT for all of them. What is missing is **the calls in `agent_core/hosted_client.py`** and a single "what applies to this repo and task" answer: a developer should not stitch together nine reads.
- **There is one PAT class**: `POST /api/tokens` mints a token for one person in one org, with no scopes. No new permission class is needed.
- **`POST /api/packets` exists** and creates only `draft` packets; the audit's "no packet write" looked only at the client. **What does not exist** is creating the plan's approval over HTTP. `_run_feature_planning` writes the packet and the `feature_spec_build` approval through `monitoring_db` directly, which on a developer's machine is a local SQLite the app never sees.
- **Nothing reaches a developer's machine from the app** — no push, no job claim, no runtime webhook (audit §3.3).

## Decision

### 1. Mid-task context is one read, per repo connection and optionally per dossier

`GET /api/runtime/context?repo_connection_id=<id>[&dossier_id=<id>]` — read-only, PAT or cookie, org taken from the caller's identity, `404` for a connection or dossier in another org. It returns:

- **`repo`** — the connection id and `remote_url`, and the **repo profile** text with its version (what `.sdlc-agent/AGENTS.md` materializes from, ADR 0096).
- **`product`** — every stored baseline section for the connection's product: `arc42_section`, text, status, `version`, content hash. Sections with no row are listed by number under `absent` — never silently left out.
- **`blocks`** — the blocks this connection realizes, the seams they provide or consume, and each seam's consumers (`block_realizations`, ADR 0093).
- **`dossier`** (only when `dossier_id` is given) — its section texts and statuses, the required-packet status, and this connection's `repo_handoff` **verbatim** with its §05 version stamp (ADR 0094 §3). **Never the work kind** (ADR 0107 §4).
- **`context_version`** — a hash over the sorted list of every included item's identity and version.

It does **not** return the docs mirror (the developer has their own checkout), compiled skills (their own route already exists), or the section digest (a gate input, not context).

**One endpoint, not a family.** The existing narrow reads stay for the app; the runtime uses the bundle. `agent-cli plan-context` and `context` call it when a PAT is configured, and write the repo profile to `.sdlc-agent/AGENTS.md`.

### 2. Context is pinned, not live

A submission carries the `context_version` it was drafted against, and the server stores it with the draft. When the Tech Lead opens the plan to mark it ready, the app shows whether the product's context has moved since — **surfaced, not enforced** (ADR 0039). Claude Code may re-read mid-task; if the version changed it tells the developer. It never silently mixes two versions into one plan.

### 3. A plan drafted anywhere lands through one submit route

`POST /api/runtime/plan-submissions` — PAT or cookie. It carries the task-file content, the `feature_spec` payload (summary, alternatives), the optional `dossier_id` / `handoff_packet_id` / `repo_connection_id`, any persona-tagged **questions**, the `context_version`, an optional `supersedes_packet_id`, and a caller-chosen `submission_key`.

The server:

1. **Checks the drafting persona** (ADR 0151 §3) — the owning Tech Lead slot or the admin, else `403`.
2. If the submission carries **questions**: opens the `planning_question` gates exactly as ADR 0108 §1–§2 does, and creates no plan.
3. Otherwise: creates a **`draft`** `feature_spec` packet and one `feature_spec_build` approval **assigned to the Tech Lead**. It signs nothing and approves nothing.
4. With `supersedes_packet_id`: supersedes that draft and withdraws its still-pending approval.
5. **Idempotent on `submission_key`**: a repeat returns the same ids, and creates nothing new.

The hosted planning job uses **the same server helper**, directly against the database. So a plan from the app and a plan from Claude Code arrive in the same shape (ADR 0149 §3). **When `agent-cli plan` / `level-2` run on a developer's machine they never write the local database.**

**A failed submit is an error, not a spool.** The CLI exits non-zero and keeps the drafted `task.md` on disk. ADR 0044's spool is for *reporting what happened*; a plan the next person depends on that silently waits on a laptop is exactly the defect ADR 0149 §3 names.

### 4. "Ready to build" is the Tech Lead's click in the app

The Tech Lead (or the admin) approves `feature_spec_build` in the app. That click **signs the `feature_spec` packet** (so ADR 0101 admission passes) and records the plan as ready. **It queues nothing** (ADR 0149 §2). The in-chat "looks good" in the `feature-planning` skill stops being an approval: the skill submits.

### 5. Claude Code pulls the work that is ready for it

`GET /api/runtime/ready-work` — for the calling person, scoped to the slots they hold (dossier assignment or org-scoped slot, ADR 0151 §2; an admin sees the whole org). It lists:

- **ready** — signed plans with no successful build reported against their packet id (ADR 0107's `runs.packet_id`),
- **sent back** — plans whose `feature_spec_build` was rejected and not yet superseded, **with the reason**,
- **fix ready** — approved `code_correction_patch` items waiting to be applied (ADR 0153 §4),
- **waiting on questions** — the caller's submissions with open `planning_question` gates.

The `feature-build` skill calls it at the start of a session; `feature-planning` calls it after a submit. The app's Inbox and the existing email notifications stay the human-facing signal. **There is no push into a developer's machine** — a pull by the tool that is about to act is enough, and adds no channel to secure.

### 6. A sent-back plan is revised and resubmitted; it does not restart

Sending back is `reject` (with a reason) on `feature_spec_build`, in the app. Claude Code reads the reason through `ready-work`, drafts a revision, and submits it with `supersedes_packet_id`. The Tech Lead marks the new version ready. The build stays blocked until then, because admission needs a signed packet.

### 7. A question goes through the existing gate; the answer re-plans on our servers

A question Claude Code cannot answer is submitted (§3.2) as a `planning_question` routed to its persona. Answering it in the app re-runs planning **as a hosted job** against the per-run clone (ADR 0108 §3, ADR 0149 §1). The result lands as a new draft for the Tech Lead, and `ready-work` shows it. The Claude Code session does not wait on the answer — there is no mid-run channel (ADR 0108 §5), and there is no second approval route.

## Consequences

- **Three new routes** (`runtime/context`, `runtime/plan-submissions`, `runtime/ready-work`) and their `hosted_client` calls — public surfaces, so each gets a `map/05` row.
- `_run_feature_planning`'s local database writes are replaced by the shared submit helper; the plan approval creation moves server-side.
- A developer without a PAT cannot plan from Claude Code. That is intended: the result has to reach the app.
- `hosted_client` stays standard-library only (its module rule).

## Rejected

- **A family of fine-grained runtime reads.** Nine round trips per task, and no single version to pin a plan to.
- **Live context with no version.** A plan could not be checked against what its author saw.
- **Reuse `POST /api/packets` for plans.** It creates a bare packet; a plan also needs its gate, its questions and idempotency, and a second call is a half-written plan when the first succeeds and the second fails.
- **Spool failed submits like run reports.** Hides a missing plan behind a warning.
- **Push "ready" to the developer's machine.** Needs an inbound channel into customer laptops; the tool that acts can ask.
- **Send-back closes the plan; start again from the dossier.** Throws away a draft the Tech Lead only wanted adjusted.
- **Answer questions inside the Claude Code chat.** A second place where a persona's answer is recorded — the same two-sources-of-truth problem ADR 0149 rejected for approvals.
