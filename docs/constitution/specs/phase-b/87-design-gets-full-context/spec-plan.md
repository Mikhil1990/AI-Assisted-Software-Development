# Spec Plan: Design gets full context — every planning run reads one bundle and shows what it read

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U44** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0238](../../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md)
(one source; the bundle gains four inputs; Claude Code gets repo docs through `plan-context`) · amends
[0152](../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §1.
**Status:** `partial` · 2026-10-01 · unit U44 · session A built `tasks/01`–`02`; session B built `tasks/03` (the "What this run read" panel, verified in a browser on a local stack) and `tasks/04` (`plan-context`/`context` print `repo_docs` and the other run inputs; both SKILL.md files, plugin 0.6.16, map rows 02–05 and the help paragraph) — and contract C2a (code facts scoped by the brief's blocks, A8 verified on an object-shaped `touches`). **Not verified:** the owner's live demo (A13, waits for the owner's deploy); the full `uv run pytest` (N8 — owner said not to run tests this session; no count claimed against 691); the `qe-draft` draft appearing (N4 — needs a real GitHub App credential; the diff to `qe_draft.py`/`pr_goal_review.py` is empty); Postgres; a real model. No migration, no new test.
**Request:** [06-design-gets-full-context](../../../requests/06-design-gets-full-context/request.md)

Moves the whole of request 06's scenario: *"I sign the Analysis on a request, open the request, and on
its Design step I see what the Design run read … and in Claude Code, `agent-cli plan-context` for the
same request prints the same repo docs."* The contract is request 06's
[contract.md](../../../requests/06-design-gets-full-context/contract.md) (C1–C10, acceptance rows A1–A13,
N1–N8). Nothing here re-decides it.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` → `tasks/02` | none | the bundle carries repo docs, the session digest, answers and learnings; every planning run loads it once, writes the profile and digest into its clone, fills the prompt in the contract's order under its caps, and stores a context manifest on the `feature_spec` packet; a failed load fails the run and records why |
| B | `tasks/03` → `tasks/04` | none | the Analysis and Design steps of the request page show "What this run read"; `plan-context` / `context` print the same slices; the plugin skills pass the ids; map, help, and the demo |

Order is strict: A → B. Each task file's Evaluation Criteria are verified in full before the next task
in the group starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. The owner runs the full suite once at the end
(owner preference); a session records the count it finds and says so if it differs. **No new test**
(K7).

**Deploy:** pushing to `main` deploys app.vyomgrid.com — never without the owner asking (K8). The demo
(`tasks/04`) runs after a deploy the owner asks for.

**Postgres:** every store function this spec calls exists on both backends
(`list_repo_docs_pages`, `get_repo_docs_page`, `get_session_by_dossier_id`,
`find_planning_question_approvals`, `list_dossier_learnings`, `merge_dossier_meta`). No store function is added.

---

## Problem

Request 06's evidence (2026-10-01): the hosted Design run enqueued at §12 sign-off
(`agent_monitoring/api/_app.py:5944-5950`) gets only the signed Analysis summary plus whatever its
per-run clone holds:

- The brief and the repo docs are never read.
- Answers and learnings arrive only through a replay's argv files.
- The clone has no `.sdlc-agent/AGENTS.md` (`agent_core/cli/_clone.py`), so the rules slot is empty.
- The clone has no `session-digests/`.
- No `--files` are passed, so Product Understanding scopes to nothing.

Claude Code gets none of the repo docs (ADR 0231 §5 left this open).

## Decisions Required Before Implementation

All closed 2026-10-01 by request 06's contract (owner read-back ✓ 2026-10-01, statement #7).

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Per input: does Design get it, in what form, from where~~ | ~~C1 → ADR 0238 §1–§2; C2 → VD2~~ |
| ~~2~~ | ~~Which other runs get it~~ | ~~C3 → VD1~~ |
| ~~3~~ | ~~How the run gets the repo profile~~ | ~~C4 → VD3~~ |
| ~~4~~ | ~~How Claude Code receives repo docs~~ | ~~C5 → ADR 0238 §3; VD9~~ |
| ~~5~~ | ~~Prompt order and caps~~ | ~~C6 → VD4, VD5~~ |
| ~~6~~ | ~~Replay / recycle~~ | ~~C7 → VD6~~ |
| ~~7~~ | ~~Missing or too large~~ | ~~C8 → VD7, VD8~~ |
| ~~8~~ | ~~B4 (level 1 follows the brief's repo list)~~ | ~~C9 → out of scope~~ |
| ~~9~~ | ~~The five evidence conflicts~~ | ~~C10 → ADR 0238 (X4); ledger entry (X1, X2)~~ |

## Verified Decisions

- **VD1 — One loader, three callers** (C1, C3). New module `agent_core/cli/run_inputs.py` with
  `load_run_inputs(org_id, repo_connection_id, dossier_id, repo_root, *, phase)`.
  - **Callers:** `_cmd_plan_against` (`full`, `analysis`, `design`) and `_cmd_level_2_against` (whose
    dossier is the hand-off packet's `subject_id`).
  - **Transport, by the same switch `_submit` uses** (`agent_core/cli/plan_build.py:335`):
    - `AGENT_PLATFORM_HOSTED_WORKER == "1"`, or no `AGENT_PLATFORM_PAT`: call `build_runtime_context`
      in-process on `monitoring_db.get_connection()`. Manifest `source` = `hosted_db`.
    - Otherwise: `hosted_client.get_runtime_context`. Manifest `source` = `api`.
  - It lives in `agent_core/cli/` because that package already imports `agent_monitoring`
    (`plan_build.py:19`). No new module edge from `agent_core/context/`.
  - **No connection id:** nothing is fetched. The repo-scoped rows say `none: no repo connection — not
    loaded`, and the dossier rows say `none: no request — not loaded` (N1's wording).
  - **Connection id but no dossier id:** the repo-scoped inputs only (repo docs, profile). The dossier
    rows say `none: no request — not loaded`.
- **VD2 — Bundle shape** (C1, C2). `build_runtime_context` adds:
  - **`repo_docs`** (top level): every row of `db.list_repo_docs_pages`, in its `page_key` order. Each
    row is `{page_key, title, version, content_hash, status, body_md}`; the body comes from
    `db.get_repo_docs_page`. A connection with no rows gives `[]`.
  - **`dossier.session_digests`**: from `db.get_session_by_dossier_id`. One entry
    `{session_id, digest_markdown, reviewed_at, expires_at}` when `digest_markdown` is non-null,
    else `[]`.
  - **`dossier.intake_answers`**: every row of `db.find_planning_question_approvals(dossier_id=…)`
    that passes `_maybe_resume_planning`'s filter (`agent_monitoring/api/_helpers.py:6309-6316`):
    status `approved` or `rejected`, not `kill`, has `answers`, has no `resolved_via`. Ordered by
    `created_at`. Each row is `{approval_id, persona, stage, questions, answers, resolved_at}`.
    This is the same set a replay's `--clarifying-answers` file holds.
  - **`dossier.dossier_learnings`**: `db.list_dossier_learnings`, newest first, each with
    `{event, origin_kind, origin_type, origin_id, author_persona, author_user_id, created_at, text}`.
  - **`context_version` items** gain `["repo_docs_page", page_key, version]`,
    `["session_digest", session_id, reviewed_at or digest sha256]`, `["intake_answer", approval_id,
    resolved_at]` and `["learning", origin_id or created_at, created_at]`.
  - The docstring and the route doc (`agent_monitoring/api/_app.py:1752-1755`) are updated to say that
    the bundle still never includes the docs mirror, compiled skills, the **section** digest, or
    `work_kind`.
- **VD3 — Into the clone before Product Understanding** (C4).
  - The profile text goes into the clone through `agent_core/cli/native.py::_materialize_repo_profile`
    (imported, not copied).
  - The digest goes into the clone through
    `agent_core/context/docs_bridge.py::materialize_session_digests(repo_root, sessions)`, with the
    bundle's digest entries passed as rows `{id: session_id, digest_markdown, expires_at}`.
  - Both writes happen before `ProductUnderstandingAgent().execute`.
- **VD4 — Prompt order** (C6). `feature_planning.DEFAULT_USER_TEMPLATE` becomes, in this order:
  - `## Product rules / constitution` `{{PRODUCT_RULES}}`
  - `## Repo docs` `{{REPO_DOCS}}`
  - `## Product Understanding context` `{{PU_CONTEXT}}`
  - `## Past incidents …` `{{PAST_INCIDENTS}}`
  - `## Feature brief` `{{FEATURE_BRIEF}}`
  - `## Intake answers` `{{CLARIFYING_ANSWERS}}`
  - `## Learnings from this request` `{{DOSSIER_LEARNINGS}}`
  - `## Session digests` `{{SESSION_DIGESTS}}`
  - `## Analysis handover …` `{{ANALYSIS_HANDOVER}}`
  - `## Feature request` `{{FEATURE_REQUEST}}`

  Learnings move out of the clarifying-answers slot (`feature_planning.py:764-765`) into their own slot.
  An empty slot renders `(none)`.

  **Slot formats:**
  - **Repo docs:** each kept page as `### <title> (\`<page_key>\`, v<version>)` and its body. Then
    `Other pages (not included — over the cap):` and one `- <title> (\`<page_key>\`)` per page left out.
  - **Brief:** `qa_engineering._render_brief(brief)` (imported).
  - **Answers:** the `_append_answer_lines` format, `[<persona> · <approval_id>] Q: …` / `A: …`.
  - **Learnings:** `_compose_dossier_learnings_file`'s front-matter block per entry, so U13 citations
    by `origin_id` keep working.
  - **Digests:** `### Session <session_id>` and its markdown.
- **VD5 — Caps, in characters** (C6). They are applied by the loader, and only there, so Claude Code
  gets the same slice:

  | Input | Cap (characters) |
  |---|---|
  | profile | 16,000 |
  | repo docs (bodies only) | 24,000 |
  | brief | 6,000 |
  | intake answers | 6,000 |
  | learnings | 6,000 |
  | session digests | 8,000 |

  - **Trimming:** whole items in order (pages in `page_key` order; learnings and digests newest first)
    while they fit. The item that crosses the cap is cut at the cap and ends with `… (cut at the cap)`.
    Later items are left out. Repo-docs items left out are listed by title and key (VD4).
  - **Code facts:** the Product Understanding render with its existing cap (ADR 0121), unchanged.
  - **Scoping code facts** (C2): when `--files` is empty, `ContextBus.modified_files` = the entries of
    `brief.touches` (a list, or a comma-separated string split on `,` and stripped) that exist as
    files in the clone. `--files`, when given, wins.
    *Amended 2026-10-01 (contract C2a, owner statement #14):* the brief's `touches` is the object
    `{block_keys, seam_keys, repos, note}`. Code facts take the realization `path`s of the bundle's
    `blocks` whose `block_key` is in `touches.block_keys`, kept where the path is a file in the clone
    (the list/string shape above still works if it ever appears). `--files` still wins. The change is
    `agent_core/cli/run_inputs.py::_touches_files` only, with no new fetch: the bundle already carries
    `blocks[].realizations[].path` for this repo.
  - `feature_planning` `max_tokens` is unchanged.
- **VD6 — Replay and recycle** (C7). The stashed argv is unchanged, so a re-run calls the loader again
  and reads the latest state; its manifest carries the new `context_version`. When the argv has
  `--clarifying-answers`, the answers slot is that file and the bundle's `intake_answers` is not
  rendered. The manifest row then counts the file's `Q:` lines and has source `replay file`. The same
  applies to `--dossier-learnings` and the learnings row.
- **VD7 — The context manifest** (C8). The loader returns, with the slot texts:

  ```
  {"phase", "source", "context_version", "inputs": [7 rows in this order:
   brief, intake_answers, learnings, session_digests, repo_docs, repo_profile, code_facts]}
  ```

  Each row is `{key, label, state: included|trimmed|none, count, chars_kept, chars_total, version,
  reason}`.
  - **Labels:** `brief`, `intake answers`, `learnings`, `session digests`, `repo docs`,
    `repo profile`, `code facts`.
  - **`none` reasons** (exact):
    - `none: no brief drafted yet`
    - `none: no answered questions on this request`
    - `none: no learnings on this request`
    - `none: no sessions on this request`
    - `none: not generated yet` (repo docs)
    - `none: repo not onboarded` (profile)
    - `none: the brief names no files` (code facts)
    - plus VD1's two "not loaded" reasons.
  - **Storage:** `_run_feature_planning` puts the manifest on `submission_body["context_manifest"]`,
    beside the existing `context_version`. `submit_plan` copies it to
    `payload["context_manifest"]` (`agent_monitoring/plan_submissions.py`, next to `context_version`).
  - The HTTP `PlanSubmissionRequest` (`_helpers.py:421`) gains `context_manifest: Optional[dict] =
    None`.
  - `packet_types.PACKET_TYPES["feature_spec"].optional_fields` gains `"context_manifest"`, and nothing
    else changes there.
  - A run that ends in clarifying questions stores no packet, so it has no manifest.
- **VD8 — A failed load is loud** (C8). If the bundle read raises (`RuntimeContextNotFound`,
  `HostedClientError`, or any DB error):
  1. The run starts its run record and finishes it `failed` with
     `Could not read this request's context (brief, answers, learnings, repo docs, profile): <reason>.
     Nothing was drafted.`
  2. It prints the same line to stderr and returns `1`.
  3. On the DB-direct path with a dossier, it calls `merge_dossier_meta(…, {"run_inputs_error":
     {"phase", "reason", "at"}})`. A later successful load of the same phase clears it
     (`{"run_inputs_error": None}`).
  4. `GET /api/dossiers/{id}` exposes it as `run_inputs_error`, read the way `feature_brief_error` is
     (`_app.py:5089`).

  No LLM call happens before the load.
- **VD9 — Claude Code** (C5). `cmd_plan_context` and `cmd_context` call the same loader's render (no
  second slicer) when `_fetch_runtime_context` returns a bundle. Their output JSON gains `repo_docs`
  (the rendered slot text), `repo_docs_pages` (the kept page keys), `feature_brief`, `intake_answers`,
  `dossier_learnings`, `session_digests`, `context_version` and `context_manifest`. Existing keys are
  unchanged.
  - The `feature-planning` skill's `plan-context` call (`claude_plugin/skills/feature-planning/SKILL.md:74-77`)
    and the `feature-build` skill's `context` call (`…/feature-build/SKILL.md:107`) add
    `--repo-connection-id <id> --dossier-id <id>` when the developer has them. The skill text says
    where to find them: the request page's id, and Settings → Repos.
  - The plugin version is bumped once.
- **VD10 — The panel** (contract Scenario; C8). On the request page, the **Analysis** and **Design**
  `StageBlock`s (`agent_monitoring/frontend/src/pages/Dossier.tsx:3116`) each render
  "What this run read":
  - **Which packet:** the newest `feature_spec` packet, any status, whose
    `payload_json.context_manifest.phase` is that stage's phase. A `level-2` run is `analysis`; a
    `--phase design` run is `design`.
  - **Rows:** one per manifest input, in VD7's order:
    - brief: `brief — v<n>, <chars> characters`
    - intake answers: `intake answers — <n>, <chars> characters`
    - learnings: `learnings — <n> rows`
    - session digests: `session digests — <n>`
    - repo docs: `repo docs — <n> pages, <chars> characters`
    - repo profile: `repo profile — <chars> characters`
    - code facts: `code facts — <n> files from the brief`
  - A trimmed row adds `trimmed: kept <chars_kept> of <chars_total>`; a `none` row shows its reason.
  - Under the rows: `Read <date>, context <first 12 of context_version>`.
  - **Run failed:** when `run_inputs_error.phase` matches and is newer than the packet, the panel shows
    `This run did not start: <reason>` in place of the rows.
  - **No manifest:** no panel — there is no run of that phase yet.
  - Words only, never colour alone (ADR 0162).
  - The stage's `empty` test (`Dossier.tsx:3120-3126`) treats a present panel as content.
- **VD11 — The Design prompt names its inputs** (Walk 5). `DESIGN_SYSTEM_PROMPT` (`feature_planning.py:202-230`) adds:
  - the brief, intake answers, learnings, session digests and repo docs to its list of inputs;
  - this rule: *"Where a repo-docs page or a learning shaped the spec, cite it inline: the page key in
    backticks, the learning by its `origin_id`."*

  Then `uv run python scripts/render_agent_rules.py --write` and `--check` (ADR 0106).

## Existing System Fit

- **Reused, not copied:** `build_runtime_context`, `hosted_client.get_runtime_context`,
  `_materialize_repo_profile`, `materialize_session_digests`, `_render_brief`, the `_submit` transport
  switch, `merge_dossier_meta`, the `feature_brief_error` exposure pattern, and `latestFeatureSpecPacket`'s
  selection style.
- **One new module:** `agent_core/cli/run_inputs.py` — the loader, the render and the manifest.
- **Changed:** `runtime_context.py`, `plan_build.py` (both `_against` functions), `feature_planning.py`
  (template, Design prompt, slot fill), `plan_submissions.py`, `packet_types.py`, `_helpers.py`
  (`PlanSubmissionRequest`), `_app.py` (route doc and `run_inputs_error`), `native.py`, the two
  `SKILL.md` files, `Dossier.tsx`, `types.ts`.

## Blast radius

- **The bundle:**
  - Old keys are unchanged. `context_version` moves once for every caller (ADR 0238 Consequences;
    surfaced, not enforced).
  - Payload size grows by the repo-docs bodies, uncapped server-side because the caps live in the
    loader.
- **`level-2` (Analysis):**
  - Its prompt gains the new slots.
  - Its Product Understanding now scopes to the brief's `touches` (it passed none before).
  - Its packet gains `context_manifest`.
- **The all-in-one `plan`:**
  - Unchanged in output shape.
  - With no connection id it gets the manifest note only.
  - A bare `--repo-path` run still uses DB-direct submit against the local SQLite.
- **Replay and recycle:** the argv is unchanged. VD6 dedupe.
- **Not touched:**
  - `cmd_build`: the learnings read at `plan_build.py:865-871`.
  - `qe_draft.py:174`, `pr_goal_review.py:134`.
  - The `AGENT_REPO_ROOT` session routes.

## Review Notes — regressions that pass a naive reading of the criteria

1. **Product Understanding's own digest reader drops digests when the clone has no docs-bridge index**
   (`agent_core/agents/product_understanding.py:383-395`, "degrades to *no digests*"). The digest
   reaches the prompt through VD4's `{{SESSION_DIGESTS}}` slot from the bundle, not through
   Product Understanding. The VD3 clone write is for the existing reader only. Do not count the clone
   file as "received".
2. **Learnings must not appear twice.** The old append into `clarifying_answers`
   (`feature_planning.py:764-765`) is removed when the separate slot lands. Otherwise a replay with
   `--dossier-learnings` prints them twice (VD6).
3. **The manifest is truthful about cuts.** `chars_kept` counts what entered the prompt text, not what
   the bundle held. A9 is checked against a set larger than 24,000 characters, not assumed.
4. **The panel picks the phase, not "the latest packet".** `latestFeatureSpecPacket` returns the Design
   packet once Design runs, so the Analysis step would show Design's inputs if it reused that helper.
5. **A hosted run never reads over HTTP.** The worker has no PAT and is marked
   `AGENT_PLATFORM_HOSTED_WORKER=1`. A loader that tries `hosted_client` first fails every hosted run
   (VD8 would then fail it loudly; the criteria catch it, but do not build it that way).
6. **`effective_prompt_hash` moves** for every `feature_planning` call (new template). This is
   expected, so do not chase it as a regression.

## Boundaries and deferrals (recorded, not decided here)

- B4 / level 1 reading the brief's repo list — out of scope (C9).
- A7, refresh on push, Section B2/B3 — out of scope (owner #6).
- The section digest stays out of the bundle (ADR 0152 §1).
- Raising `feature_planning` `max_tokens` — not done; an empty reply raises at the client (ADR 0122).

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C1 | A1 | `tasks/01` | 1 |
| C1, C2 | A2 | `tasks/03` | 1 |
| C1, C2 | A3 | `tasks/03` | 2 |
| C1, C2 | A4 | `tasks/03` | 3 |
| C1, C2 | A5 | `tasks/03` | 4 |
| C1, C2 | A6 | `tasks/03` | 5 |
| C2, C4 | A7 | `tasks/03` | 6 |
| C2 | A8 | `tasks/03` | 7 |
| C6, C8 | A9 | `tasks/03` | 8 |
| C8 | A10 | `tasks/03` | 9 |
| C8 | A11 | `tasks/03` | 10 |
| C5 | A12 | `tasks/04` | 1 |
| C3 | N1 | `tasks/02` | 1 |
| C3 | N2 | `tasks/02` | 2 |
| C3 | N3 | `tasks/02` | 3 |
| C3 | N4 | `tasks/04` | 2 |
| C7 | N5 | `tasks/02` | 4 |
| C8 | N6 | `tasks/02` | 5 |
| C3 | N7 | `tasks/02` | 6 |
| — | N8 | `tasks/04` | 3 |
| Scenario | A13 | `tasks/04` | 6 |

21 rows, matching the contract's 21 acceptance rows (A1–A13, N1–N8).

## Constitutional Alignment

- One loader module and one bundle extension. No new service, datastore, table, queue or framework
  (N9), and no migration.
- The seam change — what the bundle carries — is carried by ADR 0238 (K1).
- Models are reached through `LLMClient` with existing config (A6).
- Hosted runs read the per-run clone and the database, never `/app` (ADR 0149).
- The profile is never committed (ADR 0096).
- No new test (K7).
