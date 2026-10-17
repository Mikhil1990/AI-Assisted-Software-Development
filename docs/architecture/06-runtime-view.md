# 6. Runtime View

*arc42 section 6. Eight scenarios. A, B and H are the headline flows — the analysis-only path that
exists end-to-end today, the request→plan→code→merge work cycle that operationalizes the
dashboard-first HITL decision ([ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md)), and the repo lifecycle behind the product brain.
C–G cover the paths a reader still has to reverse-engineer from code: onboarding, incident
ingestion, the hosted webhook path, drift detection, and — the one nothing else documents —
**what happens when a human says no**.*

> **Step-level detail lives in [workflows/](workflows/01-repo-and-product-brain.md)** — the standing,
> code-anchored workflow references: [01 repo & product brain](workflows/01-repo-and-product-brain.md)
> (connect a repo · build the brain · connect a cloud · keep it current) and
> [02 persona work cycle](workflows/02-persona-work-cycle.md) (request → close, every gate). This
> section is the summary; those are the detail — each step there is a table row with its route,
> function and build status, re-verifiable against code.

| | Scenario | Status |
|---|---|---|
| A | [PR-triggered change impact + safeguard](#scenario-a--pr-triggered-change-impact--safeguard-built) | ✅ |
| B | [The work cycle: request → plan → code → approve → merge](#scenario-b--the-work-cycle-request--plan--code--approve--merge) | ⚠️ gates built; where each step runs is decided-not-built (ADR 0149) |
| C | [Repo onboarding](#scenario-c--repo-onboarding-built) — internal substrate | ✅ |
| D | [Incident ingestion](#scenario-d--incident-ingestion-built) | ✅ |
| E | [Hosted webhook path](#scenario-e--hosted-webhook-path-built-not-deployed) | ⚠️ |
| F | [Eval / drift detection](#scenario-f--eval--drift-detection-built) | ✅ |
| G | [**Rejection**](#scenario-g--rejection-what-happens-when-a-human-says-no) | ⚠️ underspecified |
| H | [The repo lifecycle: connect → read → build the brain → keep it current](#scenario-h--the-repo-lifecycle-connect--read--build-the-product-brain--keep-it-current) | ⚠️ hosted path built; server-only reading is decided-not-built (ADR 0149) |

## Scenario A — PR-triggered change impact + safeguard (built)

1. A PR is opened or `agent-cli impact` is run (the `code-correction` skill then writes the safeguard patch).
2. **Product Understanding** scopes context to the modified files (dependency graph + business
   rules + relevant synced docs).
3. **Change Impact Analysis** computes a deterministic blast-radius/severity score
   (`compute_degrees()`/`get_keystones()`) and an LLM narrative, citing **Incident Learning**'s history
   if the diff touches previously-incident-flagged code.
4. If the diff matches a past incident above a configured severity, **Code Correction** generates a
   patch. With `--require-patch-approval` (or the blast-radius-triggered variant), the patch **pauses
   for approval** — the **Developer** persona sees it in the dashboard's approval inbox before it ever
   touches the repo.
5. Tech Lead approves the pre-apply gate in the dashboard → **no server-side apply** (unit R19,
   ADR 0153 §4): the approval marks `patch_data.ready_for_developer = true` and the Tech Lead's own
   Claude Code applies the patch, runs the test command, and opens the PR (ADR 0152 §5). Merging the
   resulting PR is a GitHub action under the customer's own branch rules — our servers never merge
   (ADR 0153 §4); the `code_correction_pr` gate that once recorded it was retired by ADR 0180.
6. Every step's `ContextBus` snapshot and both approvals are visible on the run detail page — full
   detail: [status/current-implementation.md](../status/current-implementation.md).

Full detail diagram: [../diagrams/00-implemented-execution-detailed.mmd](../diagrams/00-implemented-execution-detailed.mmd).

## Scenario B — The work cycle: request → plan → code → approve → merge

How any piece of work moves once a product is onboarded, drawn to
[ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)'s
split: **our servers do the non-code steps, a developer's Claude Code writes the code, and every
decision is made in the app.** Who decides each gate is
[hitl-decision-model.md](../product/hitl-decision-model.md); the approval as data is
[approval-model.md](../product/approval-model.md); the plain-language version is
[help/roles-and-reviews.md](../help/roles-and-reviews.md).

**Legend:** ✅ built · **decided-not-built** = decided by ADR 0149, waiting on unit **R19**
([unit-catalog](../roadmap/unit-catalog.md)) — today's code still does the old thing named beside it.

**Who may act on each step** is [ADR 0151](../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1, built 2026-09-17 (spec phase-d/30 session A): every gate
has one owning persona, and only that persona or the org admin acts on it — everyone else gets
`403`, on all six decision verbs. A gate with no feature dossier resolves its owner through the
org-level role slot (Settings → Org roles). **A decision needs a browser session** — an API token
(Claude Code, the VS Code extension) is refused on every approve, reject, sign and ratify route.

```
 any org member ── raises a request + kind ───────────────▶ level-1 intake (app)  ✅
                                                                  │  persona set ratified
                                                                  ▼
 our servers: level-2 planning, routed questions, packets ─▶ persona gates (app)  ✅
   (per-run clone — decided-not-built)                            │
                                                                  ▼
                        Tech Lead marks the plan ready to build (app)  ✅
                                                                  │
                                                                  ▼
 developer's Claude Code: build on local checkout, self-check ─▶ submits to the app
                                                                  │
                                                                  ▼
                  ui_review · test plan · Tech Lead escalation · merge gate (app)  ✅
                                                                  │
                                                                  ▼
                        close-time go/no-go (app) ✅ → skills compiled from the work ✅
```

1. **Raise.** Any org member writes a request and picks one of nine kinds — `feature`,
   `enhancement`, `bug`, `incident`, `security`, `tech_debt`, `hotfix`, `compliance`, `other`
   (`WORK_KINDS`, [ADR 0104](../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)) ✅.
   Raising is open to anyone and is not yet a workflow (ADR 0149 §6).
2. **Intake.** The request **is** the `level_1_decision` approval. The kind seeds the computed
   persona set ([ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md));
   the **Product Manager** (or the admin substitute, never the requester) approves the feature and
   ratifies the set ✅. That approval also ratifies dossier §03 — the PM has no separate
   `feature_spec` gate any more (ADR 0151 §1; a gate already pending on an older dossier still
   holds the close until the PM resolves it) ✅.
3. **Plan — on our servers.** Level-2 planning runs as a hosted job; clarifying questions reach the
   tagged persona as `planning_question` approvals and the answer re-runs planning
   ([ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)) ✅;
   the ratified set opens its gates — `feature_scope`, `test_coverage`, `ux_intent`,
   `security_review` ✅.
   - **Built (session D, tasks/05, VD11):** `level-2`, `plan` and `open-dossier` clone a per-run
     checkout through `agent_core/cli/_clone.py::per_run_checkout` — never `/app` — deleted on exit
     including when the job raises (ADR 0015: no working tree rests between jobs). Unit R22 ([ADR 0193](../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md),
     the ADR 0015 amendment):** the git objects such a checkout is cloned from may rest in a
     per-connection mirror for at most 24 h — the job's own checkout is still a throwaway, deleted
     on exit; any cache miss or failure falls back to the fresh clone. A replay or recycle whose stashed argv
     names only a local `--repo-path` (a pre-R19 native run) is refused with a reason, never run
     against `/app`. `audit`'s hosted path (`--repo-connection-id`, no `--repo-path`) also clones
     through the helper; **decided-not-built:** `sre-digest`, `infra-audit`, `pipeline-audit`
     still default to `--repo-path "."` when invoked with no path — no enqueue site in this codebase
     fires them that way today, and nothing yet routes them through the same helper either.
   - **Built (session F, tasks/07, VD13/VD15):** only the persona who owns the workflow (or the
     admin substitute) may draft its steps (ADR 0149 §4, ADR 0151 §3) — `POST
     /api/runtime/plan-submissions` checks the `feature_spec` packet's owner (the Tech Lead) before
     writing anything, and `agent-cli plan`/`level-2` on a developer's machine pre-flight the same
     check over `?check_only=true` **before constructing an LLM client**, exiting non-zero on `403`
     with no model call spent.
   - A persona with Claude Code may draft the plan there instead; **built:** the result submits to
     the app in the exact same shape (`agent_monitoring.plan_submissions.submit_plan`, one function,
     never two copies) — `POST /api/runtime/plan-submissions` from a developer's machine (via
     `hosted_client.post_plan_submission`, or `agent-cli submit-plan` for a natively-drafted plan),
     DB-direct with `identity=None` for the hosted worker. A failed submit exits non-zero and keeps
     the drafted `task.md` on disk — never spooled.
4. **Ready to build — in the app.** The `feature_spec_build` card is the **Tech Lead's** (dossier
   Tech Lead, else the org Tech Lead slot, else the earliest admin as substitute) and shows the
   spec being signed ✅. **Mark ready to build** signs the `feature_spec` packet and **queues
   nothing** — no hosted `build` job, no task file on our servers
   ([ADR 0152](../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §4) ✅.
   An in-chat "looks good" is never the approval.
5. **Code — on the developer's machine.** Feature Build runs in the developer's Claude Code against
   their local checkout, self-checks with Change Impact Analysis and opens a draft PR ✅. Its "apply
   this?" prompt is the developer's own go-ahead, not an approval
   ([ADR 0107](../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §3).
   **Built (session F, tasks/07, VD14):** `agent-cli ready-work` (`GET /api/runtime/ready-work`)
   tells the developer which signed plans are ready, which were sent back and why, and which
   approved fixes are waiting — scoped to the personas/dossiers they hold. `ready` is computed from
   a succeeded `feature-build` run carrying the packet id, not from approval status alone.
6. **Review — in the app.** `ui_review` when UI files changed and `ux_designer` is ratified
   ([ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)),
   the QA-signed test plan on `feature_build_pr`, Tech Lead escalation on a large blast radius, then
   the merge gate ✅. Every gate takes the six decision verbs ✅.
7. **Close.** The close-time go/no-go is the second of the two unconditional human stops
   ([ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7) ✅;
   finished work feeds the compiled per-agent skills
   ([ADR 0112](../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)) ✅.

**Dashboard/PR sync rule (applies to A and B):** the hosted approval inbox is the decision
surface; the PR receives **one idempotent sticky comment when the human decides** — the approve
assessment, or [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)'s blocking
comment — and **nothing before it**: no commit status, no check run, no draft→ready transition
([ADR 0064](../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md),
which narrowed ADR 0001's original write-back-on-every-approval rule). The reverse — a human commenting
directly on the PR reflecting back into the dashboard — is still not built (⬜).

---

## Scenario C — Repo onboarding (built)

This is the **internal** substrate a repo needs before agents can score it — the hand-built path this
repository itself uses. A **customer** connecting a repository in the web app is Scenario H.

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

## Scenario H — The repo lifecycle: connect → read → build the product brain → keep it current

How a customer's repositories become the product brain and stay current, drawn to
[ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
§1–§2: **our servers do all the reading, against a per-run clone; a local checkout is only for a
developer writing code.** Clicks and screens are in [help/connect-your-repo-and-cloud.md](../help/connect-your-repo-and-cloud.md);
today's machinery, including the local/hosted choice this replaces, is in
[07-deployment-view.md](07-deployment-view.md).

**Legend:** ✅ built · **decided-not-built** = decided by ADR 0149, waiting on unit **R19**
([unit-catalog](../roadmap/unit-catalog.md)).

1. **Connect.** An admin says how many repositories make the product and connects each one in
   Settings ([ADR 0139](../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md)) ✅.
   Read access is granted here — the VyomGrid GitHub App, or a read-only provider token in the org's
   own secret store ([ADR 0070](../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §1–§3) ✅ —
   and is a condition of connecting. **decided-not-built:** no "hosted or local" choice. Today the
   form still asks, and defaults to local.
2. **Read — on our servers.** Onboarding clones the repository into a sandboxed, per-run clone and
   wipes it afterwards; no working tree is kept (git objects may rest up to 24 h, below)
   ([ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md), as amended) ✅
   for a hosted connection. Unit R22 ([ADR 0193](../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md)): the repo-reading jobs that follow (plan, level-2, audit,
   open-dossier's PR path) may draw each throwaway checkout from a per-connection mirror whose git
   objects rest for at most 24 h — objects only, never a working tree, never a credential, deleted
   at disconnect; the reads themselves still run against a per-run throwaway, deleted on exit.
   **decided-not-built:** this is the only path. Today a local connection
   hands the admin an `agent-cli onboard` command instead.
3. **Build from the reads — on our servers.** The codebase map (built per run, not stored), the
   verbatim documentation mirror, the repository profile, the product-scoped baseline sections
   01/03/12 derived from stored inputs
   ([ADR 0135](../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)),
   and the AI-led clarifying questions on Product
   ([ADR 0140](../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)) ✅
   on the hosted path. Today a local connection's onboarding never starts understanding — that path
   goes away with R19.
4. **Keep it current.** A push webhook re-reads the connection, and **Re-read** in Settings does the
   same by hand ✅. The costly understanding pass re-runs only on first read, all repositories read,
   a new repository, or an admin's click — never on a push
   ([ADR 0141](../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md)) ✅.
   **decided-not-built:** today a push against a local connection only marks a re-read as due.
5. **What a local checkout is for.** Only a developer's Claude Code writing code (Scenario B step 5).
   Nothing in steps 1–4 needs one — **decided-not-built** until R19 removes the local path.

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

Approve no longer applies server-side ([ADR 0153](../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4 — Scenario A step 5); RepoLock/JobWorkerPool semantics: [05-building-block-view.md](05-building-block-view.md)
§ Level 2a and [08-crosscutting-concepts.md](08-crosscutting-concepts.md).
