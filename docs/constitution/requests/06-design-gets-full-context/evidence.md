# Evidence — request 06

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-01 · **By:** Claude Code · Sonnet 5.5

## SCENARIO TODAY

The owner has not stated a scenario (request.md: `owner to state`), so there are no scenario steps to
walk. The rows below are the objective's own inputs (statements #1, #3): does each one reach the Design
run today. "Design run" = the hosted `plan --phase design` job enqueued when §12 is ratified; "Analysis /
level-2 run" = `planning_phase="analysis"`.

| Objective input | Reaches the Design run today? | `path:line` |
|---|---|---|
| The brief (feature brief) | No code on the Design path reads it | `agent_core/cli/plan_build.py:66-260`, `agent_core/agents/feature_planning.py:725-790` (no read of `get_dossier_feature_brief`); readers are `agent_core/cli/qe_draft.py:174`, `agent_core/cli/pr_goal_review.py:134`, `agent_monitoring/runtime_context.py:206` |
| Intake answers | Only if `--clarifying-answers` is in argv; the §12 enqueue carries none | `agent_monitoring/api/_app.py:5944-5950`, `agent_core/cli/plan_build.py:225-226` |
| Learnings | Only if `--dossier-learnings` is in argv; the §12 enqueue carries none; the Analysis packet's payload carries them but the handover text does not print them | `agent_monitoring/api/_app.py:5944-5950`, `agent_core/cli/plan_build.py:227-228`, `agent_monitoring/plan_submissions.py:387-396`, `agent_core/cli/plan_build.py:580-630` |
| Session digests | Read from `<clone>/session-digests/`; no caller writes that folder into a per-run clone | `agent_core/agents/product_understanding.py:377-395,436-448`, `agent_core/cli/docs_ops.py:177,263`, `agent_monitoring/api/_app.py:3913,3940`, `agent_monitoring/api/_helpers.py:7481,7639` |
| Repo docs (the U41 set) | Not read by any planning code; stored in the hosted DB, served to the SPA only | `agent_monitoring/api/_app.py:2277-2330`; no `repo_docs` in `agent_core/cli/plan_build.py`, `agent_core/agents/feature_planning.py`, `agent_monitoring/runtime_context.py` |
| Repo profile | Read from `<clone>/.sdlc-agent*/AGENTS.md`; the per-run clone helper contains no write of it | `agent_core/agents/product_understanding.py:451-459`, `agent_core/agents/feature_planning.py:789-806`, `agent_core/cli/_clone.py` (no `AGENTS`/`repo_profile`/`materializ` match) |

## KNOWN

**What the Design run is, and what it is handed (finding #9)**

- Ratifying section 12 signs the Analysis packet and enqueues one `plan` job with argv `--phase design --analysis-packet-id <id> --dossier-id <id> --org-id <org> --repo-connection-id <id>`; no `--clarifying-answers`, `--dossier-learnings`, `--request` or `--request-file` — `agent_monitoring/api/_app.py:5944-5950`.
- The level-2 session (`cmd_level_2`) runs `planning_phase="analysis"`, not Design — `agent_core/cli/plan_build.py:778`.
- In a Design run, the request text is the signed Analysis packet's `summary` — `agent_core/cli/plan_build.py:86-93,179`.
- The Design run builds its context bus from that text, `--files`, and two optional files (`--clarifying-answers`, `--dossier-learnings`) — `agent_core/cli/plan_build.py:220-228`.
- Product Understanding and Incident Learning then run; Feature Planning is called with `analysis_handover_text` for the Design phase only — `agent_core/cli/plan_build.py:231,241,378-383`.
- The handover text carries: summary, plain summary, acceptance criteria, alternatives, risks, terms, constraints, UX intent, decisions required, decisions verified — `agent_core/cli/plan_build.py:580-630`.
- The handover text has no section for the dossier's learnings, the feature brief, intake answers, or session digests — `agent_core/cli/plan_build.py:580-630`.
- The Design system prompt names the Analysis handover plus the Product Understanding context (dependency graph + product rules) as its inputs and says to ground the spec's acceptance criteria in the handover's — `agent_core/agents/feature_planning.py:202-210,229-230`; it names no brief, learnings, digests or repo docs.
- The Design prompt's slots are: product rules, PU context, clarifying answers, past incidents, analysis handover, and the request — `agent_core/agents/feature_planning.py:246,250,262,266`; they are filled at `agent_core/agents/feature_planning.py:776-780`.
- Learnings are appended to the clarifying-answers slot only when `context.metadata["dossier_learnings"]` is set — `agent_core/agents/feature_planning.py:764-765`.
- A feature_spec packet's payload carries `dossier_learnings` composed from the dossier's rows — `agent_monitoring/plan_submissions.py:387-396`; the build command reads them back from the admitted spec packet — `agent_core/cli/plan_build.py:865-871`.
- A planning replay after an answered question adds a `--clarifying-answers` file, and a `--dossier-learnings` file only for action `plan` — `agent_monitoring/api/_helpers.py:6333-6343`; a recycle adds learnings for a dossier `feature_spec` — `agent_monitoring/api/_helpers.py:6919-6924`.
- The Analysis phase can also be dispatched client-side from a developer's Claude Code as `agent-cli plan --phase analysis` — `agent_monitoring/api/_helpers.py:444-451`.

**The feature brief**

- The brief is stored on the dossier (`feature_brief_json`) — `agent_monitoring/migrations/versions/0065_dossier_feature_brief.py:26`.
- It is set by intake (`agent_core/cli/dossier.py:441`), by the test-plan draft (`agent_core/cli/qe_draft.py:255`), and by each plan submission (`agent_monitoring/plan_submissions.py:441-453`).
- It is read by the test-plan draft (`agent_core/cli/qe_draft.py:174`), the PR goal review (`agent_core/cli/pr_goal_review.py:134`) and the runtime-context bundle (`agent_monitoring/runtime_context.py:206-214`).
- Level 1 is stated to read no brief before or after its resolution — `agent_monitoring/api/_helpers.py:5675-5678`.

**Session digests**

- Product Understanding reads digests from `<repo_root>/session-digests/*.md`, filtered through the docs bridge, and returns none when the folder is absent — `agent_core/agents/product_understanding.py:377-395,436-448`.
- Digests are stored in the database (`sessions`) — `agent_monitoring/migrations/versions/0010_sessions.py:8-12`.
- Digests are written to disk by `agent-cli materialize-session-digests` (`agent_core/cli/docs_ops.py:177`), by `write-session-digest` (`agent_core/cli/docs_ops.py:263`) and by session routes into a path read from `AGENT_REPO_ROOT` — `agent_monitoring/api/_app.py:85-92,3913,3940`, `agent_monitoring/api/_helpers.py:7481,7639`.
- `AGENT_REPO_ROOT` is described as local/single-repo deployments only, and its absence turns the routes into a 503 — `agent_monitoring/api/_app.py:85-92`.
- `ContextBus` has a `session_digests` field — `agent_core/context/context_bus.py:34`; `render_for_prompt` renders the PU context, and the prompt slots listed above have no digest slot — `agent_core/context/context_bus.py:53-79`, `agent_core/agents/feature_planning.py:246-266`.

**The code (finding #10)**

- The hosted Design run regenerates `codebase-map.json` into the per-run clone before it runs; a failure is logged and does not stop the run — `agent_core/cli/plan_build.py:31-45,60-61`.
- Product Understanding reads that map and scopes by `modified_files`; the Design run passes `args.files or []` — `agent_core/agents/product_understanding.py:443-470`, `agent_core/cli/plan_build.py:220-222`.
- The §12 Design enqueue has no `--files` — `agent_monitoring/api/_app.py:5944-5950`.
- The PU render has JSON data plus an edges table and an endpoints table — `agent_core/context/context_bus.py:53-79`.

**The repo profile (finding #16)**

- Product Understanding takes rules from `resolve_repo_profile_dir(repo_root)/AGENTS.md` — `agent_core/agents/product_understanding.py:451-459`; Feature Planning's fallback reads the same file and returns `""` if it is absent — `agent_core/agents/feature_planning.py:789-806`.
- The profile is written into a tree by `RepoOnboarder.materialize` at onboarding (`agent_core/agents/onboarding.py:312-317`) and by the developer-side `_materialize_repo_profile` (`agent_core/cli/native.py:20-40,77`), whose only caller is `_fetch_runtime_context` (`agent_core/cli/native.py:77`) — itself called only from `cmd_context` and `cmd_plan_context` (`agent_core/cli/native.py:89,143`).
- `.sdlc-agent*/` is gitignored and "never committed" by decision — `.gitignore:54`, `docs/decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md:115-119`.
- `agent_core/cli/_clone.py` contains no match for `AGENTS`, `repo_profile`, `materializ` or `sdlc-agent`; its `per_run_checkout` yields a clone of the connection's repo — `agent_core/cli/_clone.py:327-337`.
- No call to `get_runtime_context`, `_fetch_runtime_context` or `_materialize_repo_profile` is in `agent_core/cli/plan_build.py` — `agent_core/cli/plan_build.py` (grep).
- The repo profile is stored per connection and served in the runtime bundle as `repo.repo_profile` — `agent_monitoring/runtime_context.py:57-62`.

**How Claude Code receives repo docs today**

- ADR 0231 §5 states the rest of the set reaches the developer's Claude Code through our runtime as context and that the delivery (command, bundle, slice) is a Section B decision — `docs/decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md:52-56`.
- `GET /api/runtime/context` returns `repo` (with the profile), `product` (sections), `blocks`, and, with a dossier id, the dossier sections, required packets, hand-off, `feature_brief` and `feature_brief_log` — `agent_monitoring/runtime_context.py:42-62,196-230`.
- Its docstring and route doc say it never includes the docs mirror, compiled skills, the digest, or `work_kind` — `agent_monitoring/runtime_context.py:48-50`, `agent_monitoring/api/_app.py:1752-1755`.
- No match for `repo_docs` in `agent_monitoring/runtime_context.py`, `agent_core/hosted_client.py`, `agent_core/cli/native.py` or `claude_plugin/` (grep).
- The repo-docs set is read through `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs` (page list) and `.../repo-docs/pages/{page_key}` (one page) — `agent_monitoring/api/_app.py:2277-2330`.
- `plan-context` accepts `--repo-connection-id` and `--dossier-id`, and uses them only when `AGENT_PLATFORM_PAT` is set — `agent_core/cli/_main.py:750-759`, `agent_core/cli/native.py:50-60`.
- Its output holds `product_understanding`, `product_rules_full`, `past_incidents`, `incident_blind_spots`, `product_sections`, `blocks` — `agent_core/cli/native.py:155-164`.
- The feature-planning skill's documented `plan-context` call passes `--repo-path`, `--files`, `--output` and no `--repo-connection-id` or `--dossier-id` — `claude_plugin/skills/feature-planning/SKILL.md:74-77`.
- The feature-build skill's documented call passes `--repo-path` and `--output` only — `claude_plugin/skills/feature-build/SKILL.md:107`.
- The build command reads learnings from the admitted spec packet — `agent_core/cli/plan_build.py:865-871`.

**Level 1 and the brief's repo list (finding #12, noted only)**

- The brief carries `touches` (files) from the open-dossier pass — `agent_core/cli/dossier.py:168,448`.
- Level 1 resolves without reading the brief — `agent_monitoring/api/_helpers.py:5675-5678`.

**Impacted ADRs and workflows (read for this request, 2026-10-01)**

- ADR 0217 §3 (Analysis and Design are two runs; Design reads the signed Analysis handover as its input) is still `Proposed` overall — `docs/decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md:3-6,22-23`.
- ADR 0221 §2: the hosted `level-2` job runs Analysis, signing §12 starts Design, and the all-in-one run stays for planning outside a request (the plugin's `feature-planning`, a bare `agent-cli plan`) — `docs/decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md:38-41`.
- ADR 0152 §1: the runtime-context bundle returns repo profile, product sections, blocks and the dossier half, and does not return the docs mirror, compiled skills, or the section digest ("a gate input, not context"); never the work kind — `docs/decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md:23-31`. `plan-context` and `context` call it when a PAT is configured — same file `:33`. Context is pinned by `context_version`, surfaced not enforced — same file `:35-37`. The hosted planning job and Claude Code share one submit helper — same file `:51`.
- ADR 0196 §3 puts the brief in the bundle and names "the planning runs that consume the bundle" as its consumers — `docs/decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md:104-121`; the brief is never signed and never blocking — same file `:1`.
- ADR 0195: the brief accumulates by same-call appends and read-time composition and joins the U12/U13 ledgers, never duplicates them — `docs/decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md:1`.
- ADR 0189 (title): the `dossier_learnings` ledger feeds later cards, planning re-runs and the build — `docs/decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md:1`.
- ADR 0117: `feature_planning` user template is ordered product rules → PU context → feature request → clarifying answers, so the prefix repeats across clarifying rounds — `docs/decisions/0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md:81`. ADR 0122 recorded `feature_planning` runs at `max_tokens` 4000 (Format A 1131–1488 characters, Format B 5249–5661) and added incidents to the stable half — `docs/decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md:31-32,114`. ADR 0121 recorded `session_digests` at ~70 tokens, empty on that repo — `docs/decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md:30`.
- ADR 0149: every hosted job that reads a repo (`plan`, `level-2`, replay, recycle …) runs against the per-run clone, never the worker's own working directory — `docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md:37-40,77`.
- ADR 0015 carries named exceptions for the doc mirror (0075), the clone cache (0193) and repo docs (0232): a stored copy is allowed there — `docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md:3`, `docs/decisions/0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md:7-8,24`.
- ADR 0096 §6: the repo profile is materialized per run at `.sdlc-agent/AGENTS.md` and never committed — `docs/decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md:115-119`; ADR 0231 §3 amends its §1 — same file `:3`.
- ADR 0049: the digest is written in two stages and retrieved by `ProductUnderstandingAgent._load_session_digests` over the docs bridge — `docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md:26-28`.
- A recycle/replay re-runs from a stashed argv: a Design run stashes `--phase design` and `--analysis-packet-id` — `agent_core/cli/plan_build.py:107-123`; the replay adds the clarifying-answers file and, for action `plan`, the learnings file — `agent_monitoring/api/_helpers.py:6339-6343`.
- Other readers of the same inputs that a change to them would touch: the full-run `plan` path used by the plugin (`agent_core/cli/plan_build.py:66-260`), `cmd_level_2` (`agent_core/cli/plan_build.py:669-780`), `cmd_build` (`agent_core/cli/plan_build.py:865-871`), the test-plan draft (`agent_core/cli/qe_draft.py:174`), the PR goal review (`agent_core/cli/pr_goal_review.py:134`), the runtime-context route (`agent_monitoring/api/_app.py:1743-1770`), and the packet payload key list that includes `dossier_learnings` (`agent_monitoring/packet_types.py:99`).

## UNKNOWN

- Whether a Design run on the production request `422e003c` actually received an empty `.sdlc-agent/AGENTS.md`, or an empty session-digests folder — searched: `docs/status/product-brain-and-repo-docs-correction.md` (finding #16 says "Not fully confirmed", `docs/status/product-brain-and-repo-docs-correction.md:78-80`), `docs/status/agent-context.md`; no log digest or prod snapshot was run in this session.
- Whether the hosted worker's environment sets `AGENT_REPO_ROOT` (which would give the server a `session-digests/` folder, not the clone's) — searched: `agent_monitoring/api/_app.py:85-100`, `docs/architecture/07-deployment-view.md` not read in this session.
- Which of the objective's inputs the owner treats as already served by the Analysis packet (the handover carries risks, terms, constraints, UX intent) — no owner statement on it; statements.md has only #1–#3.
- Whether the Analysis phase run itself (client-dispatched or level-2) receives the brief, intake answers or repo docs — searched: `agent_core/cli/plan_build.py:669-780` (level-2: handover scope text + clone-based PU/IL only); the client-dispatched path was not traced.

## CONFLICTING

- Ledger finding #9 names the design job `level-2` and says it is given the hand-off packet id and the repo — `docs/status/product-brain-and-repo-docs-correction.md:58-64` · vs · the code, where `cmd_level_2` runs the **Analysis** phase (`agent_core/cli/plan_build.py:778`) and the Design job is `plan --phase design --analysis-packet-id` enqueued at §12 ratify (`agent_monitoring/api/_app.py:5944-5950`).
- The ledger says session digests are "stored in the database" and planning "looks for them in the clone's `session-digests/` folder" — `docs/status/product-brain-and-repo-docs-correction.md:63-64` · vs · `AGENT_REPO_ROOT` path used by the session routes, described as local/single-repo only — `agent_monitoring/api/_app.py:85-92`. (Both agree on the database; they differ on which folder a hosted Design run could see; not resolved by the code read here.)
- ADR 0196 §3 says the planning runs consume the bundle that carries the brief — `docs/decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md:104-121` · vs · the hosted Design run never calls the bundle (`agent_core/cli/plan_build.py:66-260`, no `get_runtime_context`) and the plugin's documented `plan-context` call carries no `--repo-connection-id` or `--dossier-id` (`claude_plugin/skills/feature-planning/SKILL.md:74-77`).
- ADR 0152 §1 excludes the section digest from the bundle as "a gate input, not context" — `docs/decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md:31` · vs · ADR 0049 retrieves digests into `ProductUnderstandingAgent` as planning context — `docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md:26-28`.
- ADR 0152 says the hosted planning job and Claude Code arrive "in the same shape" — `docs/decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md:51` · vs · only the developer path reads the bundle and materializes the profile (`agent_core/cli/native.py:50-77,89,143`); the hosted `plan` path reads `<clone>/.sdlc-agent*/AGENTS.md` only (`agent_core/agents/product_understanding.py:451-459`).

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.

- [x] NME-1 — What argv does the client-dispatched `agent-cli plan --phase analysis` carry (`agent_monitoring/api/_helpers.py:444-451`): `--dossier-id` and `--repo-connection-id`? Needed for contract no-break row N7 only. —
  **answered 2026-10-01 (writer, reading the code C3 names):** nothing dispatches it. The only mention is the comment at `agent_monitoring/api/_helpers.py:446-451`. No caller in `agent_core/`, `agent_monitoring/`, `claude_plugin/` or `vscode_extension/` builds that argv (grep `phase analysis`). A developer types it, and it runs the same `cmd_plan` (`agent_core/cli/plan_build.py:66`). With `AGENT_PLATFORM_PAT` set, it submits over HTTP (`agent_core/cli/plan_build.py:335,358-363`). Its argv is whatever the developer passes.
- [x] NME-2 — Which client and credential does the hosted `plan` job use to reach the app (the shared submit helper, ADR 0152:51), and does that credential authorize `GET /api/runtime/context`? Needed for the writer's transport for contract C1, not C1 itself. —
  **answered 2026-10-01 (writer):** the hosted worker uses no client and no credential. With `AGENT_PLATFORM_HOSTED_WORKER == "1"`, `_run_feature_planning` sets `pat = None` and writes `monitoring_db` directly through `plan_submissions.submit_plan` (`agent_core/cli/plan_build.py:335,366-372`). It has the same in-process access to `agent_monitoring.runtime_context.build_runtime_context(conn, …)` (`agent_monitoring/runtime_context.py:42`). A developer's machine with a PAT uses `hosted_client.get_runtime_context` (`agent_core/hosted_client.py:648`).
