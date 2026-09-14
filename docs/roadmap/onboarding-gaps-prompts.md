# Onboarding gap fixes — session prompts

Companion to [onboarding-review-gaps.md](onboarding-review-gaps.md) (the evidence reports).
One ready-to-paste prompt per gap, in execution order. U1 and U2 already have prompts in
[docs/roadmap/unit-catalog.md](docs/roadmap/unit-catalog.md) and are intentionally absent here.

Order: **G1 → G6 → G3 → M1 → M2 → G2 → G4**. G1 is urgent (see its prompt). G6 Layer 2 carries
the only migration — it must not share a session with any other migration. G2's prompt assumes
its G1/G6 prerequisites landed so the checklist renders trustworthy state; if you run G2 before
G6, drop its Layer-1-verification line. G4 is a decision session — never emits code (N17).

Conventions every prompt assumes (from CLAUDE.md): K7 (no new tests without asking), K8 (no
commit/push/deploy without asking), N18 (all work on `main`), N17 (no code in docs/decision
sessions), one dated diary entry per session, reconcile every section the `docs_sync` hook names.
**Do not run the test suite (`pytest`/`vitest`) in any of these sessions — the user runs and
verifies tests themselves at the end.** Verify with every other real signal named in the prompt.

---

## Prompt 1 — G1: hosted-worker interview resumability (run first)

```
Refer to CLAUDE.md and onboarding-review-gaps.md § G1. Mode B implementation session, stream `agent-context`. Run it from the VS Code extension.

Context: this is a residual hole in the ADR 0131 fix (unit-catalog.md § U2, code-lane status 2026-09-15 — "fixed in code", production NOT verified). run_and_report_onboarding_interview in agent_core/cli/onboard.py loads existing_answers only in its HTTP branch (lines ~707–717); the DB-direct hosted-worker branch (lines ~719–725) reads only ontology_version, so existing_answers stays {}. Because enqueue_reindex_job re-runs the same onboard-repo job on every push fan-out and manual reindex, every hosted reindex re-runs the interview with no memory and upsert_profile_answer overwrites confirmed answer values with fresh auto proposals (version bump → ratified signatures go stale).

Read first: the phase-b implementation log's latest entries (the ADR 0131 work), ADR 0131, ADR 0071, and onboarding-review-gaps.md § G1 in full.

Do not run pytest — no baseline, no test run. I will run and verify the suite myself at the end.

Fix, smallest correct change: in the DB branch of run_and_report_onboarding_interview, load existing answers via monitoring_db.get_profile_answers(conn, org_id, product_profile_id) into the same shape the HTTP branch produces (field_key → value; check whether value_json is a raw JSON string in the row — _draft_and_store_repo_profile at cli/onboard.py ~935 calls json.loads on it — and match the HTTP branch's decoded shape exactly). Guard against a null value_json. Do not touch upsert_profile_answer's invariants (it never writes 'ratified'; that lives only in the approvals-resolve path), do not touch the HTTP branch, do not change the interview's skip logic — resumability is its existing behavior, this just feeds it.

Verify with real signals other than the test suite: (1) a live check — seed a local DB with one product_profile_answers row whose value is set, run agent-cli onboard-repo --org-id … --connection-id … in hosted mode (no PAT) against a stubbed or cheap LLM, and confirm the interview reports the answered field as resumed/skipped rather than re-answered; (2) confirm both db_sqlite and db_postgres row shapes behave the same (code read is enough).

Close the loop: reconcile every section the docs_sync hook names; one dated entry in the phase-b implementation log (stream `agent-context`) naming the ADR 0131 production-verification dependency and that the test suite was not run this session (I will run it); note that production verification of ADR 0131 + this fix is still owed after deploy. K7, K8, N18. If a verification needs production access or a deploy, stop and name it instead of doing it.
```

---

## Prompt 2 — G6: scan_root and the silent empty map

```
Refer to CLAUDE.md and onboarding-review-gaps.md § G6. Mode B implementation session, stream `agent-context`. Run it from the VS Code extension. This session carries exactly ONE migration — do not pull any other migration-shaped work into it.

Context: enqueue_reindex_job hardcodes "--scan-root", "src" (agent_monitoring/api/_helpers.py ~2536) and local_onboard_command omits the flag (so the CLI default src applies, agent_core/cli/_main.py). A repo without src/ indexes an empty or near-empty map, map_built reports done ("Your code has been read"), and every downstream artifact — baseline sections, interview detection, block proposals — is derived from a hollow X-ray with no signal anywhere.

Read first: onboarding-review-gaps.md § G6 in full; the map/ contract rows for codebase-map.json (docs/constitution/product/map/); the phase-b implementation log's latest entries.

Do not run pytest or vitest — no baselines, no test runs. I will run and verify both myself at the end.

Part 1 (no migration): after the map is built, treat files == 0 as a distinct outcome — map_built is reported with status "error" (or a new "warning" — ask me which at the start; my leaning: hard-fail a first-time onboard, warn on a reindex, matching the D11 shape of "a successful onboard with a silently empty map is the worse state") with a detail naming the scan root and the fix ("no files indexed under 'src/' — pass --scan-root <dir>"). Keep the redaction and persistence discipline unchanged. Surface it in the checklist's map_built row (extend stepDetail in OnboardingPanel.tsx).

Part 2 (the one migration): add scan_root to repo_connections (both db_sqlite and db_postgres + one Alembic migration), default "src". Accept an optional scan_root on the connect/onboard API path and persist it. enqueue_reindex_job passes the stored value instead of the literal. local_onboard_command emits --scan-root <stored>. The connect form / checklist gets a plain-language "where does your code live?" input (default src) — non-technical-admin words per ADR 0045.

Verify with real signals other than the test suite: (1) onboard a fixture repo with no src/ and confirm the checklist shows the new failure with the hint, not a green map_built; (2) onboard with --scan-root lib and confirm the map's files count reflects lib/; (3) enqueue a hosted job and inspect jobs.args_json — the stored scan root appears, never the literal; (4) the local command the API returns includes the stored scan root.

Close the loop: map/04 data-contract row for the new column if the hook names it; reconcile all named doc sections; one dated phase-b implementation-log entry (stream `agent-context`). Fold Minor M2 while here: add a doctor row reporting pending spool lines under ~/.agent-platform/spool/ (cli/jobs.py already has the doctor command). K7, K8, N18.
```

---

## Prompt 3 — G3: fix the custody claims in the customer help doc

```
Refer to CLAUDE.md and onboarding-review-gaps.md § G3. Docs-truth session (/docs-truth-check), stream `stakeholder-sync`. Docs lane only — no code changes (N17). Can run from any app.

Subject: docs/help/onboarding.md — public, customer-facing, self-described as "Everything on this page describes what the product does today". Two custody claims do not match the code:

1. §1.1 line ~105 says the AST/symbol graph (codebase-map.json) is "✅ Stored … metadata summary synced". It never is: the URL-clone index row is dropped after the map is written (agent_core/agents/onboarding.py ~500–505, cleanup_project=throwaway), the clone is deleted, and no agent_monitoring table or endpoint stores the map. Ephemeral by design — ADR 0111.
2. §0 line ~76 says "Uploaded either way: Only a structural map … plus progress status. Never your … file contents." The documentation mirror uploads and stores verbatim text of every file under constitution/, incidents/, docs/ plus top-level README/CONTRIBUTING/CHANGELOG/AGENTS/CLAUDE files (agents/onboarding.py ~74–155; ingest stores {"path", "text"} — agent_monitoring/api/_helpers.py ~2338).

Read first: ADR 0111, ADR 0070, onboarding-review-gaps.md § G3. The doc moves to match the code — never the reverse; do not "fix" this by promising a stored map.

Edits: (1) rewrite the §1.1 codebase-map.json row — generated locally / in sandbox, NOT stored on VyomGrid servers, kept only on your own machine with --repo-path, ephemeral by design; (2) rewrite the §0 "Uploaded either way" cell to enumerate what onboarding actually sends: the drafted architecture description, the questionnaire answers, a verbatim copy of your existing documentation (the doc roots), and progress status — never your source code or secrets; (3) add a §1.1 row for Documentation files (uploaded verbatim from your doc roots, stored, used for reference and contradiction checks) so the matrix has no silent category; (4) re-check §0's "What onboarding creates" list against the corrected matrix and align wording.

Verify: every custody claim in the finished doc names a code path or ADR I can check; run `uv run python scripts/render_help_docs.py --write` then `--check` so the published page updates (fail-closed guard); spec_status_rollup --check exit 0.

Close the loop: one dated entry in docs/status/stakeholder-sync.md; reconcile sections the hook names. Do not fold in unrelated doc edits. K8, N18.
```

---

## Prompt 4 — M1: the fast-track command vs the returned command

```
Refer to CLAUDE.md and onboarding-review-gaps.md § M1. Small decision + docs session, stream `stakeholder-sync`. Can run from any app (docs lane only, N17) — if the decision lands on the code side, stop and schedule it as its own code session instead.

The question: docs/help/onboarding.md's fast track (line ~38) tells the customer to run `agent-cli onboard --repo-path . --org-id … --connection-id …` inside their project directory, but local_onboard_command (agent_monitoring/api/_helpers.py ~2545) returns a `--repo-url` command — which on the customer runtime performs a plain clone relying on ambient git credentials for a private repo. Two different instructions for the same step.

Decide which surface is canonical for local mode and align the other: either local_onboard_command emits the --repo-path . form (it knows the connection is local), or the doc's fast track switches to the URL form with the ambient-credentials caveat spelled out. Ground it in ADR 0070 §4 (local-first, ambient credentials) and the onboarding-review-gaps.md § M1 evidence; recommend one; if the choice changes what the API returns, that is a code change — name it as a follow-up unit candidate rather than fixing it here (K7, K8).

Verify: the doc and the generated command agree for a local connection; render_help_docs.py --check passes.

Close the loop: one dated stakeholder-sync.md entry recording the decision and where it lives; if it needed an ADR, write it (append-only, next free number). K8, N18.
```

---

## Prompt 5 — G2: the onboarding checklist shows every step it persists

```
Refer to CLAUDE.md and onboarding-review-gaps.md § G2. Mode B implementation session, stream `frontend-ux`. Run it from the VS Code extension. Run AFTER the G1 and G6 sessions — the checklist must render trustworthy state first; if you must run it earlier, drop the map_built warning verification and say so in the log.

Context: the backend persists per-step onboarding_state for ~11 steps; CHECKLIST_STEP_LABELS (agent_monitoring/frontend/src/pages/Settings/OnboardingPanel.tsx ~115–119) renders only four (repo_reachable, map_built, repo_profile, docs_bridge), and the render loop iterates exactly those keys. Every step added by units D1/D6/D7/D9/D18 — derive_baseline, interview, mirror_docs, draft_repo_profile, compiled_skills, plus the repo_profile_contradiction / repo_profile_growth warnings — is invisible, and all of them are best-effort by design, so their failures never reach a human. A customer whose baseline was spooled-but-never-stored sees a successful onboard.

Read first: onboarding-review-gaps.md § G2 (the full step table with emit sites and shapes); the phase-b/39 spec's Review Notes if U1 has landed (do not undo its repo-row work); ADR 0045 (plain words for a non-technical admin).

Do not run pytest or vitest — no baselines, no test runs. I will run and verify both myself at the end.

Build: (1) extend CHECKLIST_STEP_LABELS in checklist order — derive_baseline "Your architecture description has been drafted", interview "Your profile questions have been answered", mirror_docs "Your documentation has been copied for reference", draft_repo_profile "Your repo notes have been drafted", compiled_skills "Your agent guides have been set up"; (2) render repo_profile_contradiction / repo_profile_growth / repo_profile_check as a warning block under the checklist (status "warning", detailed payloads), never as pass/fail rows; (3) handle the _saved_step_outcome shape — status "error" with "not saved to the database: …" renders as a failed row with that reason, not as todo; (4) extend stepDetail: interview (skipped/reason/not_saved/stats), derive_baseline (sections map like {"01": "v2", "03": "spooled"}), mirror_docs (files/reported/spooled); (5) drift guard — render any step key missing from the label map as a generic fallback row using its key name, so the next added step cannot silently skip the UI again (a step_catalog array on GET …/onboarding is the alternative; ask me which before adding an API field — my leaning is the frontend fallback, zero backend change).

Best-effort semantics are settled (VD11, Review Note 7): surface failures only — never turn a best-effort step into an onboarding failure.

Verify with real signals other than the test suite: for each status shape (done, error-not-saved, warning, skipped-with-reason) the intended icon and text render (screenshots — agree with me where they come from: local run, or app.vyomgrid.com after a deploy, which needs my yes, K8); a run whose derive_baseline was spooled shows the failed row with its reason.

Close the loop: reconcile named doc sections (backend-ui.md if the checklist contract is documented there); one dated frontend-ux.md entry. K7, K8, N18.
```

---

## Prompt 6 — G4: how the single product description gathers its inputs (decision session)

```
Refer to CLAUDE.md and onboarding-review-gaps.md § G4. Mode A decision & task synthesis session, stream `agent-context`. Docs lane only — no code (N17). Can run from any app.

The settled part — never re-ask: the architecture baseline is product-scoped, "not one copy per repository" (ADR 0092 §1; baseline_sections keyed UNIQUE(product_id, arc42_section)); one product profile per org (ADR 0077); the repo profile is thin and never carries product content (ADR 0096 §2); repos never talk to each other, all cross-repo questions go through the brain (the-product-brain.md).

The open question this session settles: baseline sections 01/03/12 are drafted from ONE repo's inputs — this clone's codebase map, README, and repo profile (agent_core/cli/onboard.py ~832–901) — and upserted into the product-scoped row. For a product spanning several repos (import-product is a supported flow), the description is effectively "last-onboarded-repo-scoped". What should the single description's inputs be?

Interrogate progressively, grounded in repository evidence; reuse the block/realization roster import-product already builds (ADR 0092/0095) as the natural aggregation vehicle. Candidate answers to weigh — recommend one with reasoning: (a) derive once per import run from the union of all the org's repos' maps + READMEs; (b) keep last-write-wins and document it as a known limit while customers are single-repo; (c) something else the evidence suggests. Option (b) is NOT a silent fallback — if you recommend it, record the limit in the unit-catalog entry and the help doc's expectations.

Also verify before deciding: whether phase-d/17's built block roster already holds everything a union-derivation needs, graph first; check docs/status/agent-context.md's latest entries for prior thinking.

Record: the answer as a new ADR (append-only, next free number) if product-shape, or Verified Decisions + struck decision rows if implementation-shape; a dated agent-context.md line; a spec + tasks/ files only if the winning option needs building. Flip nothing to built. Stop — do not implement. K7, K8, N18.
```

---

## Prompt 7 — M2: spool locality note (only if not folded into Prompt 2)

```
Refer to CLAUDE.md and onboarding-review-gaps.md § M2. Small docs + doctor session, stream `agent-context`. Run from the VS Code extension. SKIP this prompt if Prompt 2 (G6) already folded M2 in — check its log entry first.

Part 1 (docs): docs/help/onboarding.md's local-mode section gains one sentence — fail-open spools live under ~/.agent-platform/spool/ on the machine that ran the onboard; run onboarding from a machine that persists its home directory, or re-run with the same PAT to flush. Regenerate with `uv run python scripts/render_help_docs.py --write` then `--check`.

Part 2 (code, one row): `agent-cli doctor` (agent_core/cli/jobs.py) gains a check reporting pending spool lines — count the JSONL lines in the onboarding-state, baseline, doc-mirror and profile-answer spool files (paths in agent_core/cli/_common.py and cli/onboard.py) and print one row per non-empty spool with its line count, so a customer sees unsent state before it goes stale.

Verify: doctor output on a machine with a seeded spool file shows the row; render_help_docs --check passes. Do not run pytest — I will run and verify it myself at the end.

Close the loop: reconcile named sections; one dated agent-context.md or phase-b-log entry (one diary only — the phase-b log if part 2 landed). K7, K8, N18.
```