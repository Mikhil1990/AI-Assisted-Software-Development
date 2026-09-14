# 6. Runtime View

*arc42 section 6. Seven scenarios. A and B are the headline flows — the analysis-only path that
exists end-to-end today, and the full plan→build→approve→merge path that operationalizes the
dashboard-first HITL decision ([ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md)).
C–G cover the paths a reader still has to reverse-engineer from code: onboarding, incident
ingestion, the hosted webhook path, drift detection, and — the one nothing else documents —
**what happens when a human says no**.*

| | Scenario | Status |
|---|---|---|
| A | [PR-triggered change impact + safeguard](#scenario-a--pr-triggered-change-impact--safeguard-built) | ✅ |
| B | [Full plan → build → approve → merge](#scenario-b--full-plan--build--approve--merge-cycle-dashboard-first) | ⚠️ tail only |
| C | [Repo onboarding](#scenario-c--repo-onboarding-built) | ✅ |
| D | [Incident ingestion](#scenario-d--incident-ingestion-built) | ✅ |
| E | [Hosted webhook path](#scenario-e--hosted-webhook-path-built-not-deployed) | ⚠️ |
| F | [Eval / drift detection](#scenario-f--eval--drift-detection-built) | ✅ |
| G | [**Rejection**](#scenario-g--rejection-what-happens-when-a-human-says-no) | ⚠️ underspecified |

## Scenario A — PR-triggered change impact + safeguard (built)

1. A PR is opened or `agent-cli impact`/`agent-cli correct` is run.
2. **Product Understanding** scopes context to the modified files (dependency graph + business
   rules + relevant synced docs).
3. **Change Impact Analysis** computes a deterministic blast-radius/severity score
   (`compute_degrees()`/`get_keystones()`) and an LLM narrative, citing **Incident Learning**'s history
   if the diff touches previously-incident-flagged code.
4. If the diff matches a past incident above a configured severity, **Code Correction** generates a
   patch. With `--require-patch-approval` (or the blast-radius-triggered variant), the patch **pauses
   for approval** — the **Developer** persona sees it in the dashboard's approval inbox before it ever
   touches the repo.
5. Developer approves in the dashboard → `apply_and_propose_patch()` runs (apply, sandboxed test,
   push, open PR) → a second `code_correction_pr` approval is chained → Developer (or, if
   blast-radius crosses a threshold, the **Tech Lead**) approves the merge in the dashboard →
   a merge through the GitHub API using the org's GitHub App installation.
6. Every step's `ContextBus` snapshot and both approvals are visible on the run detail page — full
   detail: [status/current-implementation.md](../status/current-implementation.md).

Full detail diagram: [../diagrams/00-implemented-execution-detailed.mmd](../diagrams/00-implemented-execution-detailed.mmd).

## Scenario B — Full plan → build → approve → merge cycle (dashboard-first)

This is the six-agent closed-loop demo hook, walked persona-by-persona through the dashboard, with the
PR kept in sync at each step rather than being where the decision happens:

```
Business Stakeholder          Product Manager        Domain Expert
      │                              │                     │
      │ approves scope/priority ⬜   │ writes feature       │ answers domain
      │ (dashboard, simplified view) │ problem statement    │ clarifying question
      └──────────────┬───────────────┴──────────┬──────────┘
                      ▼                          ▼
              ┌───────────────────────────────────────┐
              │           Feature Planning              │
              │  asks 2-3 clarifying questions,         │
              │  produces spec + task breakdown         │
              └────────────────┬────────────────────────┘
                                ▼
              Product Manager approves spec in dashboard ⬜
                                │
                                ▼
              ┌───────────────────────────────────────┐
              │             Feature Build               │
              │  implements task file, self-checks via  │
              │  Change Impact Analysis, opens DRAFT PR │
              └────────────────┬────────────────────────┘
                                │  draft PR synced to dashboard run ✅
                                ▼
        ┌───────────────┬──────────────────┬──────────────────┐
        ▼               ▼                  ▼                  ▼
  QA / Test Owner   UX Designer      Tech Lead (if        Developer
  checks test        reviews UI/UX   blast-radius flagged) reviews/
  coverage ⬜         diff ⬜         escalation ⬜          merges ✅
        └───────────────┴──────────────────┴──────────────────┘
                                │
                                ▼
                    Dashboard approval → PR merge
                    (dashboard state is authoritative;
                     PR comment/status mirrors it)
```

**Status legend:** ✅ built · ⬜ not yet built — see
[../product/hitl-decision-model.md](../product/hitl-decision-model.md) for the exact per-persona build
status. Today, only the Feature Build → Developer/Tech Lead → merge tail of this chain runs
end-to-end; the Business Stakeholder/Product Manager/Domain Expert/QA/UX gates are the concrete gap
this architecture is designed to close next, not aspirational scope creep — the pipeline stages and
`ContextBus` fields to hang them on already exist.

**Dashboard/PR sync rule (applies to both scenarios):** the hosted approval inbox is the decision
surface; the PR receives **one idempotent sticky comment when the human decides** — the approve
assessment, or [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)'s blocking
comment — and **nothing before it**: no commit status, no check run, no draft→ready transition
([ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md),
which narrowed ADR 0001's original write-back-on-every-approval rule). The reverse — a human commenting
directly on the PR reflecting back into the dashboard — is still not built (⬜).

---

## Scenario C — Repo onboarding (built)

Before any agent can say anything useful about a repo, the substrate has to exist.

1. `codebase-memory-mcp` indexes the target repo; `agent_core/context/codebase_map_project.py` (CLI shim: `scripts/codebase_memory_to_codebase_map.py`)
   projects that graph into `codebase-map.json` — the dependency graph every deterministic
   score is derived from ([ADR 0010](../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)).
2. A human writes `constitution/product/product-rules.md` by hand. There is no CMS and no
   generation step; this is a deliberate cheap-substrate choice.
3. Optionally `agent-cli sync-docs --source confluence|notion` pulls pages into
   `constitution/docs/*.md` — a one-shot sync, not a live per-run query.
4. Optionally `agent-cli index-docs` builds the docs↔code bridge index so those pages can be
   narrowed to the files a diff touches instead of listed wholesale.
5. Optionally `<repo>/incidents/*.md` postmortems are added (Scenario D).

**Nothing re-runs step 1 automatically.** A stale `codebase-map.json` degrades every score
downstream of it silently — tracked in [11-risks-and-technical-debt.md](11-risks-and-technical-debt.md).

## Scenario D — Incident ingestion (built)

1. A human writes a postmortem into `<repo>/incidents/`, with YAML frontmatter carrying `title`,
   `date`, `severity`, and either `files:` or `commit:`.
2. On the next run, Incident Learning parses it. **No frontmatter → skipped with a log warning** —
   a postmortem can exist and quietly never take effect.
3. `files:` is used directly; a bare `commit:` is resolved via `git show --name-only`.
4. Change Impact Analysis cites any incident whose files match the current diff by exact path,
   basename, or one graph hop (ADR 0125), and enriches a matched postmortem that names an
   observability provider (ADR 0124); it reports blind spots for modified files no incident data
   covers.

The loop closes here: this is the mechanism by which a past failure permanently changes what a
future review warns about. Detail: [blocks/incident-learning.md](blocks/incident-learning.md).

## Scenario E — Hosted webhook path (analysis-and-gate; built, not deployed)

1. GitHub POSTs a `pull_request` event to a Cloud Function / Azure Function URL.
2. The per-cloud adapter extracts the raw body and `X-Hub-Signature-256` and hands both to the
   cloud-agnostic `GitHubWebhookHandler` — the adapter contains no agent logic, only request
   translation.
3. The handler verifies the HMAC (401 on failure), resolves the tenant from payload fields (404 if
   unknown), and **enqueues** an `impact-pr` job (`ADR 0026`) — no pipeline, no outbound fetch in
   the request path (`ADR 0059`).
4. The hosted worker runs the `impact-pr` job: exchange the GitHub App token, fetch the diff, run
   Scenario A's PU → CIA pipeline. Then, **instead of posting a PR comment**, it creates a pending
   `pr_review` approval carrying the assessment and completes the run `success`
   ([ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)).
5. The approval appears in the dashboard inbox, **unassigned** — any org member may resolve it.
6. On **approve**, `_approve_pr_review` enqueues an `impact-pr-publish` job that upserts the sticky
   PR comment with the assessment under an approved header. On **reject** (reason required), the
   same job posts the [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)
   blocking comment with the reason. **Nothing reaches the PR before the human decision.**

**Convergence with the local path:** the hosted path now gates on the same dashboard approval a
local run does ([ADR 0012](../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)),
built as unit R11 / [phase-b/28](../constitution/specs/phase-b/28-hosted-webhook-hitl-gate/spec-plan.md).
It is still **advisory** — the platform posts a comment and never blocks the merge; an org wires its
own branch protection if it wants enforcement ([ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) §3).
The `impact-pr` job's `org_id` is the Model B `tenant_id`; a gate whose tenant has no hosted org is
created but invisible until that identity gap (unit P7) closes.

## Scenario F — Eval / drift detection (built)

1. `agent-cli eval` discovers fixture cases and replays each recorded diff through the current
   prompts and model.
2. For each result, the deterministic section is **split back off** at
   `DETERMINISTIC_SECTION_MARKER` before comparison.
3. Only the LLM narrative is compared against the recorded baseline — so a failure means prompt or
   model drift, never a change in reproducible-by-construction numbers.

This split is the practical payoff of
[ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md). Coverage today is
Change Impact Analysis only.

## Scenario G — Rejection: what happens when a human says no

The path no other document describes, and the one a persona will exercise most often after
approval.

```
Persona clicks Reject, types a reason
        │
        ▼
POST /api/approvals/{id}/reject
        │
        ├─▶ resolve_approval(status='rejected', reason=…)   ✅ persisted
        │       approvals.reason, approvals.resolved_at
        │
        ├─▶ pipeline does NOT resume                        ✅ correct
        │       apply_and_propose_patch() is never called
        │
        ├─▶ the run stays in whatever status it held         ⚠️ no 'rejected' run state
        │
        ├─▶ nothing is written back to the PR                ⬜ gap — decided, ADR 0013
        │       (approval pushes to GitHub; rejection doesn't; target: blocking PR comment)
        │
        ├─▶ nothing regenerates from the reason              ⬜ gap
        │       no re-plan, no revised patch, no retry
        │
        └─▶ nothing consumes the reason afterwards           ⬜ gap
                Feedback Intelligence is a vision spec only
```

**What is actually decided:** rejection is terminal and safe — nothing is applied, and the reason is
durably recorded. The **PR write-back** ([ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md))
is built: for a local run the reject handler posts the blocking comment via `gh` (phase-d/08); for
the **hosted `pr_review` gate** (Scenario E, unit R11) the reject handler enqueues an
`impact-pr-publish` job that posts it with a GitHub App installation token — the worker, not the
`gh` CLI, and not the API request path ([ADR 0059](../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)).
A `pr_review` rejection also marks its run `rejected`. **What is not decided:** whether a rejected
patch should be regenerable from its reason. See
[../product/approval-model.md](../product/approval-model.md) § Open questions.

## Concurrency note (applies to A, B, and E)

`POST /api/approvals/{id}/approve` on a patch item runs `apply_and_propose_patch()` **inside the
HTTP request handler**, while an `agent-cli correct`/`build` invocation can run the same function
against the same checkout at the same time — both doing `git checkout -b` on one working tree.
`orchestrator.RepoLock` serializes them. `JobWorkerPool` additionally caps global and per-tenant
concurrency and kills a job that exceeds its wall-clock budget. See
[05-building-block-view.md](05-building-block-view.md) § Level 2a.
