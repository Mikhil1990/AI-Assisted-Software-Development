# 0202. The test plan is drafted by a hosted job when a build's PR is reported — never inside the developer's build command

**Status:** Accepted — decided 2026-09-24 (Mode A, unit **U18**, stream `agent-context`). Spec
[phase-b/68](../constitution/specs/phase-b/68-the-test-plan-is-drafted-where-the-build-is-reported/spec-plan.md).
**Date:** 2026-09-24
**Amends:** [ADR 0200](0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)
§3 (the call site) by name. Everything else in ADR 0200 stands — the seventh agent, what it
reads, what it produces, drafting-only, the recycle target.
**Builds on:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
§1 (our servers do all non-code work; Claude Code writes code and only submits),
[ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) (a native run
reports through `POST /api/runs`), [ADR 0107](0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md)
§1 (a native run carries its dossier / packet id), [ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
(the request path enqueues; the worker does the I/O), [ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§1–§2 (the App reads the PR through one token path), [ADR 0201](0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)
§1 (fail open with a visible marker — unchanged, now recorded on the hosted run).

## Context

The U17 code review (2026-09-24) found the QE agent never runs on the product's real path. It was
wired into `agent-cli build` (`cmd_build`), and:

- the hosted app never runs `agent-cli build` (ADR 0149: the app never enqueues a `build` job);
- a developer builds through the Claude Code `feature-build` skill, which applies the patch and
  calls `report-run` — and never calls the QE agent (`SKILL.md` Steps 0–5);
- when a developer *does* run `agent-cli build` by hand, its packet and brief writes land in their
  own local database, under a hardcoded `"local"` tenant (finding F4), not in the hosted app.

So the `qa_test_owner` never receives a draft on a real feature. The owner's ruling, 2026-09-24:
**the app writes it** — the QA draft appears on its own when the PR is reported, with no extra step
for the developer.

## Decision

### 1. The trigger is the build's own report

When `POST /api/runs` ingests a run with `action` in `FEATURE_BUILD_ACTIONS`, `status =
"succeeded"`, a `pr_number`, and a dossier (its `dossier_id`, or the dossier of its admitted
`packet_id`), and that dossier ratifies `qa_test_owner`, the route **enqueues one hosted
`qe-draft` job** — shaped like `enqueue_audit_job` (a hosted job, never
`ALLOWED_HTTP_JOB_ACTIONS`), reusing a still-queued job for the same dossier and PR instead of
duplicating it. The request path does no I/O beyond the enqueue (ADR 0059).

### 2. The job drafts from what the app already holds

`agent-cli qe-draft --org-id … --dossier-id … --run-id …` runs in the hosted worker. It reads:

- the PR diff through the GitHub App (`fetch_pr_diff_via_api`, the `impact-pr` path; the repo is
  the dossier's ratified connection whose repo name matches the run's `repo`);
- the dossier's admitted `feature_spec` payload;
- the Feature Brief **and its composed log** (`_compose_feature_brief_log` — the same composition the
  app and the runtime bundle show; fixes finding F1);
- a deterministic test-layout listing from the connection's per-run clone (`list_test_layout`).

It calls `QeAgent.draft` once and writes the draft `test_plan` packet, the brief append, and any
`[qa_test_owner|test_adequacy]` question, all under **the job's own org id** — there is no second
tenant key to disagree (fixes finding F4).

### 3. `cmd_build` no longer drafts

The QE block is removed from `agent-cli build`. **There is one drafting path, the hosted one** —
two paths writing the same packet from different databases is how F4 happened. `cmd_build`
keeps its merge-gate backstop (`_admit_ratified_set(only_types=("test_plan",))`) unchanged;
a local build sees a signed plan only if one exists in the database it reads.

### 4. Failure stays fail-open, recorded on the job's run

A failed draft (no connection match, a GitHub `403`, a model error, an empty reply) records no
packet and a run row for the `qe-draft` job with `status = "failed"`, `dossier_id` set and the
reason in `error`. That run row is the `test_plan_error` marker's single source: the dossier's
§10 view and the `test_coverage` card find it by **dossier id** (finding F7 — the PR-number join
no longer carries it). The two human ways out are ADR 0201 §1's: re-run (a new report, or an admin
re-queue of the same job) or write the plan by hand.

## Rejected alternatives

- **Keep the draft in the developer's session and upload it** (`agent-cli` posts the packet through
  `hosted_client`). Rejected by the owner: an extra step and wait on every build, a plan lost
  whenever the step is skipped, and non-code work on the developer's machine against ADR 0149 §1.
- **Keep both paths.** Two writers of one packet, from two databases, is finding F4's shape.
- **Trigger from a GitHub PR webhook.** No PR-opened event is wired to a dossier today, and the
  run report already carries the dossier join (ADR 0107); a second trigger would race the first.

## Consequences

- Findings F1, F4 and F5 are closed by construction: the block they lived in moves to a hosted job
  with one org id and its own fail-open handling.
- The native feature-build path gets a QA draft on every reported PR whose dossier ratifies QA,
  with no change to `SKILL.md` beyond what it already does (`report-run --pr --dossier-id`).
- A report without a dossier or PR number drafts nothing; the response says so.
- One new job action (`qe-draft`), no new route, no migration.
