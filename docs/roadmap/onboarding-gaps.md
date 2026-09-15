# Onboarding process review — gap reports

Review date: session of this file's creation. Review-only pass — no code changed.
Scope: what happens when a repo is onboarded (`agent-cli onboard-repo` / `POST …/onboard`),
what documents it creates, and the gaps found by reading the implementation.

Test baseline at review time: `669 passed` (per `CLAUDE.md` §8 generated rollup).
Re-baseline with `uv sync --extra dev --extra monitoring && uv run pytest` before starting any fix.

Gap index:

- **G1 (critical, code bug)** — hosted reindex re-runs the interview with no resumability and overwrites confirmed profile answers
- **G2 (medium, UX)** — UI checklist renders 4 of ~11 emitted onboarding steps; best-effort failures are invisible
- **G3 (medium, docs-truth)** — customer-facing custody claims in `docs/help/onboarding.md` do not match the code
- **G4 (decision topic, separated)** — product-scoped baseline is derived from a single repo's inputs (per user: product info is single by design; the derivation-input question is a separate topic)
- **G6 (high, code bug)** — `--scan-root "src"` hardcoded in the enqueued job; repos without `src/` onboard with an empty/partial map and a green checklist
- **Minors** — fast-track command mismatch, spool locality, sections 02/04/06/08/09 absent

Conventions that bind every fix below (from `CLAUDE.md` / guardrails):

- **K7** — do not add tests unless the user asks; run the existing suite instead.
- **K8** — no commit/push/PR without being asked. **N18** — all work lands on `main`, never a branch.
- **One migration per session, at most** (§2 grouped-session rule). None of the fixes below require a schema migration.
- ADRs are append-only — a fix that touches a decided boundary needs a *new* ADR, never an edit.
- Code lane sessions run `/tech-change` (docs → code → docs) and must reconcile every section the `docs_sync` hook names.

---

## G1 — Hosted reindex re-runs the interview with no resumability and can overwrite confirmed profile answers

**Type:** code bug (data integrity). **Severity:** critical. **Lane:** code (`/tech-change`).

### Symptom

Every hosted-mode reindex — the manual "reindex now" action *and* every push-webhook fan-out —
re-runs the onboarding interview from scratch, with no knowledge of fields the org already
answered. Fresh `auto` proposals are upserted over answers a human may have confirmed.

### Evidence (exact anchors)

1. Reindex *is* re-onboarding. `enqueue_reindex_job` is the single onboard/reindex entry point,
   shared by the checklist onboard button, `/reindex`, and the push-webhook fan-out —
   `agent_monitoring/api/_helpers.py:2507–2542`. For a `hosted` connection it enqueues
   `onboard-repo --repo-url <url> --scan-root src --org-id … --connection-id …`.
2. `cmd_onboard_repo` wires the interview whenever org + connection resolve —
   `agent_core/cli/onboard.py:391–400`.
3. `run_and_report_onboarding_interview` (`agent_core/cli/onboard.py:675–756`) loads
   `existing_answers` **only over HTTP**:
   - lines 707–717: `if api_url and pat:` → `get_profile(...)` → `existing_answers` populated
     (plus `ontology_version`).
   - lines 719–725: the `else:` branch (the hosted worker: DB access, **no PAT by design**,
     ADR 0131) reads only `profile["ontology_version"]` — **`existing_answers` stays `{}`**.
4. With `existing_answers={}`, the interview re-asks / re-proposes every field. Answers are
   reported through `report_answer` → `_post_or_spool_profile_answer` → (no PAT, org present)
   `ingest_profile_answer` in-process (`agent_core/cli/onboard.py:585–621`,
   `agent_monitoring/api/_helpers.py:2353+`).
5. `upsert_profile_answer` (`agent_monitoring/db_sqlite.py:2710–2740`): content-hash differs →
   `version = version + 1`, **value overwritten**; `status` is preserved (so `ratified` stays
   `ratified`), but the human-signed *value* is replaced by a fresh auto draft, and the version
   bump flips every ratified signature stale (the signature recorded the old version).

### Root cause

The hosted worker's DB-direct branch of the resumability read was never implemented — only the
HTTP branch was. The comment block ("Loads the ontology + the profile's existing answers
(resumability)") describes both branches; only one exists.

### Impact

- A push to a hosted-connected repo silently re-drafts the org's product profile answers.
- Human-confirmed values are replaced without a prompt; only a staleness marker shows it.
- For `writes_through_to: org_runtime_config` fields the write-through is protected (auto
  answers never write through — Review Note 4), so runtime config is *not* corrupted; the
  damage is confined to the profile answers themselves and their ratification staleness.
- Frequency: every push to every hosted connection.

### Proposed fix (smallest correct change)

In `run_and_report_onboarding_interview`, DB branch (lines 719–725), load the answers the same
way the HTTP branch does:

```python
else:
    conn = monitoring_db.get_connection()
    try:
        profile = monitoring_db.get_product_profile(conn, org_id, product_profile_id)
        if profile:
            ontology_version = profile["ontology_version"]
        existing_answers = {
            a["field_key"]: a["value_json"]
            for a in monitoring_db.get_profile_answers(conn, org_id, product_profile_id)
        }
    finally:
        conn.close()
```

Notes for the implementer:

- `get_profile_answers` returns rows with a `value_json` column
  (`agent_monitoring/db_sqlite.py:2701–2707`). The HTTP branch maps `a.get("value_json")`
  (`cli/onboard.py:714`); check whether `value_json` is already-decoded JSON or a raw string in
  each row shape and normalize both branches to the same type (`json.loads` if raw — see how
  `_draft_and_store_repo_profile` does it at `cli/onboard.py:935–937`, which calls
  `json.loads(a["value_json"])`). Match that.
- `db_postgres.py` has the same function pair — verify the row shape there too; both backends
  must behave identically.
- Guard the comprehension against a null `value_json` (an unknown/empty answer row).

### Files to touch

- `agent_core/cli/onboard.py` — the one `else:` branch (lines ~719–725).
- No DB schema change. No API change. No frontend change.

### Settled decisions to respect (do not re-open)

- ADR 0077 — one product profile per org (the lookup key is already right).
- ADR 0071 — interview answers are proposals until confirmed; `upsert_profile_answer` never
  writes `ratified` (that is only the approvals-resolve path). Do not change that invariant.
- ADR 0131 — hosted worker stores in-process, no PAT, spool never used inside the container.

### Verification criteria

1. `uv run pytest` — no regressions from the pre-fix baseline count.
2. Existing hosted-sandbox tests still pass (`tests/agent_core/test_onboard_repo_hosted_sandbox.py`).
3. A new (ask K7 first) or ad-hoc check: host a connection with one stored profile answer whose
   `value_json` is set and `status='confirmed'`/`'ratified'`, run the DB-branch interview with a
   stubbed LLM, and assert the answered field is **not** re-proposed (the interview skips it) —
   i.e. `existing_answers` reaches `OnboardingInterview.run`.
4. Manual: run `agent-cli onboard-repo --org-id … --connection-id …` twice on a hosted worker
   against a DB with pre-existing answers; the second run's interview stats must report the
   previously-answered fields as skipped/resumed, not re-answered.

### Scope

Small — one branch, one test session. No migration.

---

## G2 — UI checklist renders 4 of ~11 emitted steps; best-effort failures are invisible

**Type:** frontend gap (surfacing). **Severity:** medium. **Lane:** code (`/tech-change`, frontend-ux stream).

### Symptom

The backend persists per-step `onboarding_state` for many steps; the onboarding checklist UI
shows only the first four. Steps that are best-effort *by design* (a failure never fails the
onboard) therefore fail silently — the customer has no surface telling them the baseline was
spooled-but-not-stored, or that the interview was skipped for lack of LLM credentials.

### Evidence (exact anchors)

Steps the CLI emits into `onboarding_state.steps`:

| Step | Emitted at | Best-effort? |
|---|---|---|
| `repo_reachable` | `agents/onboarding.py:302, 308, 310` | no (hard fail) |
| `map_built` | `agents/onboarding.py:328, 336` | no (hard fail) |
| `repo_profile` | `agents/onboarding.py:339–343` | informational |
| `docs_bridge` | `agents/onboarding.py:349, 351` | yes (error recorded, onboard continues) |
| `compiled_skills` | `agents/onboarding.py:258–265` | yes (VD11) |
| `derive_baseline` | `agents/onboarding.py:386–388` | **no** (D11 hard fail) but its *save* can be `spooled` → `_saved_step_outcome` marks it `error` (`agents/onboarding.py:158–167`) |
| `interview` | `agents/onboarding.py:396–398` | yes |
| `mirror_docs` | `agents/onboarding.py:405–407` | yes |
| `draft_repo_profile` | `agents/onboarding.py:416–418` | yes |
| `repo_profile_contradiction` / `repo_profile_growth` | `cli/onboard.py:1007, 1022–1026` | warnings, de-duped on `repo_profile_version` |
| `repo_profile_check` | `agents/onboarding.py:429` | yes |

UI rendering: `agent_monitoring/frontend/src/pages/Settings/OnboardingPanel.tsx`
`CHECKLIST_STEP_LABELS` (lines 115–119) knows exactly:

```
repo_reachable: "We can reach your repository",
map_built: "Your code has been read",
repo_profile: "Your project notes",
docs_bridge: "Your documentation has been read",
```

and the render loop iterates `Object.keys(CHECKLIST_STEP_LABELS)` (line 235) — anything not in
the map is never shown. `stepDetail` (lines 131–145) likewise only formats the four.

Partial mitigation that already exists: `GET /api/orgs/{org}/repos/{repo}/onboarding`'s
`_onboarding_prerequisites` (`agent_monitoring/api/_app.py:1904–1969`) surfaces the interview's
LLM-credentials skip and the repo_reachable error as prerequisite rows — but nothing surfaces
`derive_baseline` save-failures, `mirror_docs` failures, or the contradiction/growth warnings.

### Root cause

The checklist UI was built for the phase-d/06 four-step list; units D1/D6/D7/D9/D18 added steps
without extending the label map, and nothing enforces parity between emitted step names and
rendered ones.

### Impact

- A customer whose baseline was spooled (never stored) sees a "successful" onboard; agents later
  run with no baseline and nobody knows why.
- Contradiction/growth warnings (the customer's edited profile contradicting their own repo's
  AGENTS/CLAUDE file) are persisted but never reach a human.

### Proposed fix

1. Extend `CHECKLIST_STEP_LABELS` with the remaining steps, in checklist order, plain-language
   per the ADR 0045 non-technical-admin bar:
   - `derive_baseline`: "Your architecture description has been drafted"
   - `interview`: "Your profile questions have been answered"
   - `mirror_docs`: "Your documentation has been copied for reference"
   - `draft_repo_profile`: "Your repo notes have been drafted"
   - `compiled_skills`: "Your agent guides have been set up"
   - `repo_profile_contradiction` / `repo_profile_growth` / `repo_profile_check`: warning rows,
     not checklist rows — render as a warning block under the checklist (they carry
     `status: "warning"` and detailed payloads).
2. Handle the `_saved_step_outcome` shape: a step with `status: "error"` and
   `error: "not saved to the database: …"` must render as a failed step with that reason, not as
   todo.
3. Extend `stepDetail` for the new rows: `interview` has `stats`/`skipped`/`reason`/`not_saved`
   keys; `derive_baseline` has `sections` (`{"01": "v2", "03": "spooled", …}`); `mirror_docs`
   has `files`/`reported`/`spooled`.
4. Consider a parity guard: a test (ask K7) or a backend-side constant list of step names shared
   with the frontend via the onboarding endpoint, so the next added step cannot silently skip the
   UI again. Simplest durable option: emit a `step_catalog` array on the `GET …/onboarding`
   response and render unknown steps generically as a fallback.

### Files to touch

- `agent_monitoring/frontend/src/pages/Settings/OnboardingPanel.tsx` (labels, `stepDetail`,
  warning block, fallback render).
- Optional: `agent_monitoring/api/_app.py` `api_get_onboarding` if a `step_catalog` fallback is chosen.
- `agent_monitoring/frontend/src/types.ts` — checklist step type already allows arbitrary keys
  (verify; it matched the grep for step names).

### Settled decisions to respect

- Best-effort semantics (VD11, Review Note 7): the fix must only *surface* failures, never turn
  them into onboarding failures.
- ADR 0018 / phase-d/04: the four-location shell and plain-language labels for a non-technical admin.

### Verification criteria

1. Existing frontend tests/lint pass; `pnpm` build of the SPA succeeds.
2. For each status shape (`done`, `error` with `not saved…`, `warning`, `skipped` with
   `reason`), the panel renders the intended icon and text (manual or component test if K7
   approves).
3. A run whose `derive_baseline` was spooled shows the failed row, with the reason, in the UI.

### Scope

Small-to-medium frontend session. No backend behavior change (unless the `step_catalog` option
is chosen).

---

## G3 — Customer-facing custody claims in `docs/help/onboarding.md` do not match the code

**Type:** docs-truth. **Severity:** medium (it is a public, security-adjacent document).
**Lane:** docs (`/code-docs-align` or `/docs-truth-check`). **No code change.**

### Symptom

`docs/help/onboarding.md` states custody guarantees the implementation does not hold, in both
directions. The file self-describes as "Everything on this page describes what the product does
today", "Security classification: public / customer-facing".

### Evidence (exact anchors)

1. **Over-claim — the map is not stored.** Line 105 (§1.1 Data Custody Matrix):

   > **AST & Symbol Graph** (`codebase-map.json`) … Generated locally; metadata summary synced …
   > Generated in sandbox; metadata summary synced … ✅ **Stored** (Structural symbols, file
   > names, import edges, endpoint routes).

   The code never persists or syncs the map: for a URL clone the graph index row is dropped
   after the map is written (`cleanup_project=throwaway=True`, `agents/onboarding.py:500–505`),
   the clone is deleted (`agents/onboarding.py:275–277`), the sandboxed result file carries only
   counts (`cli/onboard.py:110–118`), the final print strips `codebase_map`
   (`cli/onboard.py:513–516`), and no `agent_monitoring` table or endpoint stores it (grep over
   `agent_monitoring/**.py` finds none). Also consistent with ADR 0111 (ephemeral, no durable
   copy) and D1. Same over-claim in §0 line 83 ("a **structural map** of your code" listed under
   "the platform holds").

2. **Over-claim in the other direction — doc text is uploaded.** Line 76 (§0 table):

   > Uploaded either way: Only a **structural map** — file names, imports, API routes — plus
   > progress status. **Never your source code, secrets, or file contents.**

   The documentation mirror uploads and stores **verbatim text** of every file under
   `constitution/`, `incidents/`, `docs/` plus top-level README/CONTRIBUTING/CHANGELOG/AGENTS/
   CLAUDE files (`agents/onboarding.py:74–155`; ingest stores `{"path", "text"}`
   `_helpers.py:2338–2350` → `db.replace_doc_mirror_files`). That is customer file content
   leaving the boundary, disclosed only softly in §0 line 86 ("a copy of your existing
   documentation, for reference") and missing entirely from the §1.1 matrix.

### Proposed fix (doc edits only)

Rewrite the three spots so each claim is checkable against code:

1. §1.1 row for `codebase-map.json`: "Generated locally/in sandbox; **not stored** on VyomGrid
   servers — kept only on your own machine when you onboard with `--repo-path` (ephemeral by
   design, ADR 0111)." What *is* stored from onboarding: the drafted baseline sections, the
   profile answers, the documentation mirror, the repo profile, and the per-step status.
2. §0 "Uploaded either way" cell: replace with an accurate enumeration — drafted architecture
   description, questionnaire answers, a copy of your existing documentation (verbatim text of
   the doc roots), progress status. Never your source code or secrets.
3. §1.1: add a row for **Documentation files** (Local: uploaded from your doc roots; Hosted:
   same; Stored: ✅ verbatim text, used for reference and contradiction checks) so the matrix has
   no silent category.
4. Check §0's "What onboarding creates" list (lines 80–89) against the durable-artifact table —
   it is mostly right already; align wording with the fixed matrix.

### Files to touch

- `docs/help/onboarding.md` only.
- Note: `scripts/render_help_docs.py` publishes these pages (fail-closed guard, line 11 and
  65) — after editing, run whatever check that script's guard requires so the published copy
  updates (it renders from `HELP_DIR`).

### Settled decisions to respect

- ADR 0111 (ephemeral onboarding, no durable copy) and ADR 0070 (local-first) are the truth the
  doc must describe — do not "fix" the doc by promising a stored map; the doc must move, not the code.

### Verification criteria

1. Every custody claim in the doc has a named code path or ADR backing it (spot-check each row).
2. `render_help_docs.py`'s fail-closed check passes (the published page updates).
3. No generated-marker sections touched.

### Scope

One docs session.

---

## G4 — Product-scoped baseline is derived from a single repo's inputs (SEPARATE TOPIC — do not fix ad hoc)

**Decided 2026-09-15 (Mode A, stream `agent-context`) — [ADR 0135](../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md),
spec [phase-d/28](../constitution/specs/phase-d/28-product-scoped-baseline-derivation/spec-plan.md)
(`decisions-closed`, two task files, no migration).** Option 1 (union of inputs) wins, in its
**stored-inputs** form: sections 01/03/12 are derived DB-side from the roster + every connection's
mirrored `README` + the product profile answers, in the same position and shape as §05's
`derive_section_05_from_roster`; the per-clone derivation is removed from the onboarding path
entirely. Option 3 (accept last-write-wins) was rejected on evidence found in that session — the
stored `input_digest` is product-scoped while the input document is repo-scoped, so with two
repositories the gate can **never** match: every onboard or re-index of any repository redrafts all
three sections, overwrites, bumps `version` and stales every signature. It is a redraft loop, not a
dormant limit. The per-repo codebase-map summary and §03's map-derived `dependencies` are
deliberately lost (ADR 0135 §4) because no map is stored hosted-side (ADR 0015).

**Type:** decision/spec topic. **Severity:** high *for multi-repo products only*.
**Lane:** docs (`/product-change`) → then a spec. **Per the user: product info is single by
design — this is now only about how the single description's *inputs* are gathered.**

### Symptom

For a product spanning several repositories, the product-scoped baseline sections 01/03/12 are
drafted from whichever repo onboarded last; each onboarding overwrites the previous one's text.

### Evidence (exact anchors)

- Storage is product-scoped by decision: `baseline_sections` keyed
  `UNIQUE(product_id, arc42_section)` — `db_sqlite.py:2597–2604`,
  `upsert_baseline_section` `db_sqlite.py:2493–2518`, ADR 0092 §1 ("Product-scoped since unit
  D8 … not one copy per repository").
- Derivation input is per-repo: `_derive_onboarding_baseline_sections`
  (`agent_core/cli/onboard.py:832–901`) builds the input document from *this clone's*
  codebase map, *this clone's* README, and this connection's repo profile, then
  `derive_and_report_baseline_section` upserts the product-scoped row
  (`agent_core/cli/reporting.py:380–476`).
- Multi-repo is a supported, documented flow: `agent-cli import-product` / `POST
  /api/products/{id}/import` onboards each repository in turn
  (`agent_core/cli/onboard.py:520–552`, `agents/product_import.py`).
- The digest gate is consistent across both transport paths (my initial "asymmetry" claim was
  wrong): the HTTP digest endpoint also resolves the product-scoped row
  (`agent_monitoring/api/_app.py:2429–2453`; `repo_connection_id` is authorization only).

### Why it is separated

The user confirmed the *storage scope* is correct: one product, one description. The open
question is only **what inputs the single description is derived from**. Options to weigh in the
decision session:

1. **Union of inputs** — derive sections 01/03/12 once per import run from *all* the org's
   repos' maps + READMEs (the block/realization roster that `import-product` already builds is
   the natural aggregation vehicle, per ADR 0092/0095).
2. **Per-connection sections at a different grain** — rejected by ADR 0092 unless a new ADR
   supersedes it.
3. **Accept last-write-wins for now** — document it as a known limit while customers are
   single-repo.

Do not implement any option before that decision is recorded; anything here that silently picks
a branch is exactly the §2.2 failure mode.

### Verification criteria (for the eventual fix, whichever option wins)

1. A two-repo org's section 01 mentions material from **both** repos (or the chosen grain is
   visibly reflected).
2. Digest gating still prevents re-drafts when nothing changed (per chosen input set).
3. Ratified sections are never silently overwritten without a version bump + staleness signal
   (existing ADR 0047 §2 invariant).

### Scope

Decision session first (Mode A), then likely a phase-d spec task. Not a quick code fix.

---

## G4b — Sections 11 and 10 have the same scope mismatch, from a different cause (NOT part of G4's fix)

**Type:** decision/spec topic. **Severity:** medium, rising with dossier volume.
**Lane:** docs (`/product-change`) → then a spec. **Found 2026-09-15** while closing G4, by checking
the ledger's pinned fact that the deriver covers **six** sections, not the three G4 was written about.

### Symptom

`baseline_sections` §11 (risks & technical debt) and §10 (quality requirements) are stored
product-scoped and gated product-scoped, but derived from **one dossier's** evidence. Every dossier
open redraws them into the single product row. **Two dossiers in one repository are enough** — this
does not need a multi-repo product the way G4 does.

### Evidence (exact anchors)

- `_derive_dossier_baseline_section` → `derive_and_report_baseline_section` for `"11"` and `"10"`,
  once per dossier open: `agent_core/cli/dossier.py:270–317`.
- §11's inputs are that dossier's Change Impact + Incident Learning; §10's is a matched Feature Build
  run for that PR (`PRODUCED_BY`, `agent_core/baseline_deriver.py:42–49`).
- Storage and gate are product-scoped exactly as in G4 — `UNIQUE(product_id, arc42_section)`,
  `get_baseline_section_input_digest` (`agent_monitoring/api/_helpers.py:2344–2349`). So the gate
  cannot hold across two dossiers: each redraft bumps `version` (ADR 0047 §2) and stales the signature
  through D3.
- **Why that costs more here than for 01/03/12:** [ADR 0073](../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
  builds the SRE/Ops release sign-off on §11's staleness being meaningful. Spurious version bumps
  there degrade a gate, not just some prose.
- The six-section fact was pinned in `docs/status/agent-context.md` (2026-09-05 entry): *"Earlier
  ledger entries say '01/03/12'; five is correct"* — five then, six since §05 was added by D8.

### Why it is NOT folded into G4

Same shape, different cause, so a different fix. G4 is *repository*-scoped description against a
product row, and its answer is a union of stored descriptions
([ADR 0135](../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §1).
§11/§10 are *dossier*-scoped **evidence** against a product row; there is no union of stored
descriptions to draw on, and ADR 0073's "evidence attaches, never merges" already governs part of the
territory. Options to weigh in its own decision session — accumulate rather than overwrite; scope the
row to the dossier and project a product view; or attach per ADR 0073 and stop deriving §11/§10 into
the baseline at all. **Do not pick one here, and do not let phase-d/28 touch 11/10 in passing**
(that spec's Review Note 5).

### Scope

Decision session first (Mode A), unscheduled and un-owned. Not a quick code fix, and explicitly
**not** part of spec [phase-d/28](../constitution/specs/phase-d/28-product-scoped-baseline-derivation/spec-plan.md).

---

## G6 — `--scan-root "src"` hardcoded in the enqueued job; non-`src/` repos onboard with an empty map and a green checklist

**Type:** code bug (onboarding quality). **Severity:** high. **Lane:** code (`/tech-change`).

**Correction (2026-09-15, Mode B session, verified against a live onboard):** this write-up's
central claim — that a `scan_root` mismatch produces an empty/near-empty map — does not hold.
`agent_core/context/codebase_map_project.py::build_map`'s Cypher query (`MATCH (f:File) RETURN
f.file_path`) never filters by `root`, and `_index()` always indexes the whole `repo_path`
regardless of what `root`/`scan_root` is. Onboarding two fixture repos with code under `lib/` and
`app/` (no `src/` anywhere), with the pre-fix hardcoded `--scan-root src` still in effect, found
every file correctly. This was true before today's cbm-0.10.8 fixes commit too — `root` has always
been stored as metadata on the output JSON, never a scoping filter.

What was still built this session (Layer 1 + Layer 2 below, unchanged): the 0-file
error/warning safety net — genuinely useful, since a 0-file map *can* happen for a truly
empty/unmappable repo — and `scan_root` as a real, honest per-connection column (replacing the
hardcoded literal in the job argv and local command), on the understanding that it is metadata
shown to the admin, not an indexing scope. See `map/04-data-contracts.md` § `repo_connections`
and `map/01-feature-map.md` § F7b "A zero-file map" for the corrected contract. If scan-root
filtering is wanted, that is a separate, larger change to `build_map` (a graph-projection seam,
ADR 0006) — not attempted here.

### Symptom

A repository whose code does not live under `src/` is indexed with scan root `src`, producing an
empty or near-empty `codebase-map.json` — and the checklist still reports `map_built: done`
("Your code has been read"). Every downstream artifact (baseline sections, interview detection,
block proposals) is then derived from an empty X-ray, silently.

### Evidence (exact anchors)

1. `enqueue_reindex_job` bakes `"--scan-root", "src"` into the argv of every hosted
   onboard/reindex job — `agent_monitoring/api/_helpers.py:2533–2540`.
2. `local_onboard_command` (what local-mode admins copy-paste) omits `--scan-root` entirely —
   `_helpers.py:2545–2555` — so the CLI default `src` (`agent_core/cli/_main.py:61`) applies.
3. `RepoOnboarder._generate_map` passes `root=scan_root` to
   `codebase_map_project.generate_map_file` (`agents/onboarding.py:493–508`) — no check that the
   result is non-trivial.
4. `map_built` reports counts but nothing fails on zero: `map_detail` is built from
   `map_data.get("files", [])` etc. and notified as `done` (`agents/onboarding.py:330–336`).
5. `agent-cli doctor` only checks that `codebase-map.json` *exists* (`cli/jobs.py:325–329`) —
   presence, not content.

### Impact

- Any non-`src/`-layout repo (Java `src/main/java` maven trees may partially work; Python
  flat layouts, Go, `app/`, `lib/`, `packages/*` monorepos do not) onboards with a hollow map.
- The baseline derivation then drafts sections from README + profile text only; the interview's
  `detect_answers` loses its language signal (falls back to `pyproject.toml`/`package.json`
  sniffing, `onboarding_interview.py:63–69`).
- The failure is invisible at every layer: step green, onboard "succeeded".

### Proposed fix (two layers)

**Layer 1 — stop the silent empty map (do first, small):**

1. In `RepoOnboarder.materialize` (or `cmd_onboard_repo`), after the map is built, if
   `map_detail["files"] == 0` (or below a small floor), mark `map_built` with a distinct
   outcome — at minimum `status: "error"` (or a new `"warning"`) with a detail naming the
   scan root and the fix ("no files indexed under 'src/' — pass --scan-root <dir>"). Decide
   with the user whether an empty map should hard-fail the onboard (it is the D11-shaped
   argument: a "successful" onboard with a silently empty map is the worse state) or warn.
   Recommend: hard-fail for a first-time onboard, warn on a reindex — but that is a product
   call; ask.
2. Render that state in the UI (G2's `stepDetail` handles `map_built` — extend it).

**Layer 2 — make the scan root a per-connection property (needs a tiny design pass):**

3. Add `scan_root` to the connection (column on `repo_connections` — **one migration, its own
   session**, per the grouped-session rule) or to `org_runtime_config` if per-org is enough.
   Settable from the connect form / checklist ("where does your code live?" with default `src`).
4. `enqueue_reindex_job` passes the stored value instead of the hardcoded `"src"`.
5. `local_onboard_command` includes `--scan-root <stored>` (so the copy-paste command is right).
6. `/onboard` HTTP handler accepts an optional `scan_root` on connect/onboard and persists it.

### Files to touch

Layer 1: `agent_core/agents/onboarding.py` (or `cli/onboard.py`), frontend `OnboardingPanel.tsx`.
Layer 2: `agent_monitoring/db_sqlite.py` + `db_postgres.py` + migration, `api/_helpers.py`
(enqueue + local command), `api/_app.py` (connect/onboard handlers), `agent_core/cli/_main.py`
(no change needed — default stays), frontend connect form.

### Settled decisions to respect

- No assumption of repo layout anywhere else — check `map/` rows for the codebase-map contract
  before widening (`docs/constitution/product/map/`).
- One migration per session; the migration lands and is verified before the API/CLI fan-out.
- K7 for any new tests.

### Verification criteria

1. Onboard a repo with no `src/` directory (fixture or local check): the checklist shows the
   new warning/error with the scan-root hint — not a green "Your code has been read".
2. Onboard a repo with `--scan-root lib`: the map's `files` count reflects `lib/`.
3. Hosted path: enqueued job argv carries the stored scan root, not `"src"` (inspect
   `jobs.args_json`).
4. `uv run pytest` — full suite green from the re-baselined count.

### Scope

Layer 1 is one small session. Layer 2 is a migration session (one migration + store/route/SPA
fan-out — the "heavy half" §2 warns about; do not combine with other work).

---

## Minors (batch into whichever related session happens next)

### M1 — Fast-track command vs the command the API returns

`docs/help/onboarding.md` fast track (line 38) tells the customer to run
`agent-cli onboard --repo-path . --org-id <…> --connection-id <…>` inside their project
directory. The checklist API returns a `--repo-url` command instead
(`local_onboard_command`, `_helpers.py:2551–2555`), which on the customer runtime performs a
plain clone relying on ambient git credentials (`cli/onboard.py:324–327` — in HTTP mode no
stored credential is resolved). For a private repo, `--repo-url` on the customer machine needs
their ambient git auth; `--repo-path .` needs none. Either make `local_onboard_command` emit the
`--repo-path .` form (it knows the connection is local), or document why the URL form is the one
shown. Doc + one helper; decide which surface is canonical.

### M2 — Spool locality

All fail-open spools live under `~/.agent-platform/spool/` on the machine that ran the onboard
(`cli/onboard.py:31`, sibling spools in `cli/_common.py`). If that machine is ephemeral CI, the
unsent state is lost silently. Note it in the help doc's local-mode section ("run the onboard
from a machine that persists its home directory, or re-run with the same PAT to flush"), or add
a `doctor` check that reports pending spool lines (`cli/jobs.py` doctor already exists — one
more row).

### M3 — Baseline coverage is sections 01/03/12 only

Known-absent by plan (§8 "Still absent: drafting agents for sections 02/04/06/08/09"). Nothing
to do here; listed so a future reader of the checklist does not mistake the three drafted
sections for the intended end state. `BASELINE_SECTIONS` in `baseline_deriver.py:40` already
includes 11 and 05 for the dossier path (`cmd_open_dossier`), so the constant is ahead of the
onboarding caller — do not "fix" that apparent mismatch.

---

## Recommended order

1. **G1** — small, critical, no migration. One branch + verification.
2. **G6 Layer 1** — small, high value: stop the silent empty map.
3. **G3** — one docs session; publish-safe.
4. **G2** — frontend surfacing session (builds on G6 Layer 1's step rendering).
5. **G6 Layer 2** — migration session, on its own.
6. **G4** — separate decision/spec topic (user-agreed): how the single product description's inputs are gathered.
7. Minors M1–M3 — fold into the sessions above where they touch the same files.

Each fix session opens per §2.3: name the step, record the test baseline before the first edit,
verify each checkpoint with real signals, and close the loop (dated implementation-log entry,
map rows if a surface/contract changes).