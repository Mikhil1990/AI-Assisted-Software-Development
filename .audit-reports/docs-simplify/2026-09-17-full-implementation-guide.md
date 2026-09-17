# Implementation guide — apply the 2026-09-17 docs-simplify findings

**For:** a Claude Code session executing the cuts reported in `2026-09-17-full.md`.
**Base:** `6323786` (plus the dirty worktree present on 2026-09-17). **Nothing in this guide has
been applied yet.**
**Source of every item:** `.audit-reports/docs-simplify/2026-09-17-full.md` + the ten area passes
behind it. Each item was CONFIRMED only after locating where the information survives.

## Rules for the executing session (do not skip)

1. **Re-locate by quoted text, not line number.** Line numbers are indicative (files were dirty at
   review time). Every "Remove" below quotes enough text to grep: `grep -n '<quote>' <file>`.
2. **Never touch:** anything between `<!-- BEGIN GENERATED -->` / `<!-- END GENERATED -->` markers;
   dated ledger entries in `docs/status/` (the cuttable things in `not-built.md`/`backlog.md`/
   `direction-wedge.md` are NOT dated entries — see each item's note); ADR bodies; any spec's
   §Verified Decisions; any `**Status:**` line; `docs/archive/`; the core constitution (`00`–`99`,
   `coding-tool-prompt.md`); SKILL.md frontmatter `description`.
3. **Commit to `main` directly, only if asked** (N18, K8). No branches.
4. **Test discipline (K7):** add no tests. Run the suite at the points marked ⚠️.
5. **Work in the batch order below.** Batch 0 is correctness — do it first. Verify after each batch
   with the checklist at the end. If a quoted string no longer exists, skip that item and note it —
   do not improvise a different cut.
6. The `product-rules.md` edit (Batch 4) requires a full `uv sync --extra dev --extra monitoring &&
   uv run pytest` immediately after (⚠️) — its neighbors parse doc structure; prose-only here, but
   verify.

---

## Batch 0 — correctness defects (fix first; these are wrong text, not just fat)

### 0.1 `agent_core/context/codebase_map.py` — NO CODE CHANGE. Context only.
`ProductRules.extract_rules_for_files` (lines ~192–201) reads the repo profile
`.sdlc-agent*/AGENTS.md` wholesale since ADR 0097 §3 ("No length cap, no Guardrails-section
fallback"). The stale "machine-read" story in the docs below is what gets fixed.

### 0.2 `docs/constitution/product/map/04-data-contracts.md:1030–1036` — spliced broken sentence
Current (§05 block): "…projected and key-sorted so row order can't move the digest), assembled by
**Each realization names its repository by `(remote_url, scan_root)`…**" — the completion sits three
lines down: "`baseline_deriver.assemble_input_document("05", roster=…)` and drafted through the
**unmodified** ADR 0048 input gate" (missing "drafted by").
Fix to: "…digest), assembled by `baseline_deriver.assemble_input_document("05", roster=…)` and
drafted through the unmodified ADR 0048 input gate." Then move the realization/ADR 0143 sentences
after it. Re-read the paragraph after editing to confirm it parses as prose.

### 0.3 `docs/constitution/specs/phase-d/24-one-authored-source-per-agent/spec-plan.md:79` — mangled VD row
The lone row under `| # | Decision | Where recorded |` is: stray `~~`, 2 cells under a 3-cell
header, and the decision label ("**D5. Which agents are in scope?**") inside the VD cell.
Fix: make it a proper 3-cell row —
`| VD5 | **Exactly the four loop agents that reason natively:** change_impact, code_correction, feature_planning, feature_build. Closed from repository evidence, not asked: the other five skills carry zero quoted rule lines and shell to subprocess commands, so they have no second copy to converge. feature-planning is in scope despite having no quote — absence is the more severe case, not an exemption. | ADR 0106 (verbatim-render pipeline); the §Success Criteria footer |`
(Recover the original wording from git history if this rewrite loses nuance:
`git log -p -- docs/constitution/specs/phase-d/24-one-authored-source-per-agent/spec-plan.md`.)

### 0.4 Empty §Success Criteria stubs — restore or remove
`phase-d/19-typed-handoff-packets/spec-plan.md:76–79`, `phase-d/23-the-work-request-and-its-kind/spec-plan.md:60–62`,
`phase-d/24-one-authored-source-per-agent/spec-plan.md:81–83` each have the heading with nothing
under it. `scripts/trim_spec_plans.py`'s docstring promises `## Success Criteria` → "verbatim (the
acceptance record)", so the record was silently dropped.
Fix (preferred): recover the criteria from git history for each file and restore them under the
heading. Fix (fallback): delete the empty heading — a bare heading asserting a record that isn't
there is worse than either. Also fix the script's docstring mismatch in a follow-up `/tech-change`
if you take the fallback.

### 0.5 Jammed double tables — one blank line each
`phase-d/17…/spec-plan.md:~13–30`, `phase-d/19…:13–27`, `phase-d/23…:13–21`, `phase-d/24…:13–27`:
the `| Task | Delivers | Migration |` header immediately follows the session-table's last row.
Insert one blank line between the two tables in all four files. (Verified defect in 23 and 24; the
others are the same pattern — check each.)

### 0.6 `docs/product/README.md:16` — wrong role counts
Current: "| [personas.md](personas.md) | The eight named roles (and four vision-only roles not decided) |"
After: "| [personas.md](personas.md) | The nine named roles (and one vision-only role not decided) |"
(roster has nine rows; personas.md:132 says "nine personas"; one vision-only role.)

### 0.7 `docs/constitution/product/map/04-data-contracts.md:1473–1475` — stale route note
Current: "`POST /api/orgs` is still live pending `tasks/03`'s removal, per VD13 sequencing"
After: "`POST /api/orgs` is retired-but-kept (unit P8 tasks/03 ran; ADR 0091 VD10 kept the route —
in-app org creation is retired, the route remains for the hosted flow)"

---

## Batch 1 — CLAUDE.md (tier-1; ~2.3 KB; paid every session)

Apply to the current worktree text (the file is dirty — re-read first). All cuts CONFIRMED.

### 1.1 §4 lines ~252–256 — the `/tech-change` loop restatement → one line
Remove the whole paragraph starting "`/tech-change` is not advisory — it is S1 in the handbook:
route to the governing doc slab and read it → locate via `map/01-feature-map.md` then the graph →
check reach via `map/02-module-graph.md` fan-in…" through "…append a dated `docs/status/` entry."
Why safe: near-verbatim duplicate of skills-handbook S1 steps 1–6 (route → map/01 → map/02 +
product-rules §7 → map/04 → smallest diff → pytest → docs_sync reconcile + dated entry) and of
`tech-change/SKILL.md` Phases 1–3. A session entering the lane loads the SKILL.md.
Replace with:
"`/tech-change` is not advisory — it is S1 in the handbook, and its SKILL.md carries the full
docs → code → docs loop. Load the skill and follow it."

### 1.2 §4 lines ~258–260 — the `/product-change` mapping → fold into 1.1's sentence
Remove: "`/product-change` is S2: decide the layer (scope/priority → `status/` or `roadmap/`;
who-approves-what → `product/`; why → a new ADR; long-term → `vision/`), write it once, link from
the others, and **never re-argue a decision inside `status/`.**"
Why safe: the layer mapping is product-change SKILL.md §1's table and S2 steps 1–4 verbatim.
Replace with: "`/product-change` is S2 the same way." (Keep "never re-argue inside `status/`" — it
also lives in §9 and product-change SKILL.md §5.)

### 1.3 §4 lines ~262–264 — docs_sync mechanics → tighten
Remove: "The `docs_sync` PostToolUse hook (`scripts/hooks/docs_sync_nudge.py`) names the doc
sections bound to each file you edit, from the Phase C bridge index (`.agent-docs-bridge.db`,
rebuilt by `scripts/hooks/docs_bridge_refresh.py` on Stop). **That list is the reconcile set, not a
suggestion.**"
Replace with: "The `docs_sync` PostToolUse hook (`scripts/hooks/docs_sync_nudge.py`) names the doc
sections bound to each file you edit. **That list is the reconcile set, not a suggestion.**"
Why safe: bridge-index mechanics live in product-change SKILL.md §5 and the hook script itself.

### 1.4 §4 lines ~266–268 — S3–S11 enumeration → pointer
Remove: "Other recurring procedures are S3–S11 in the [skills handbook](…): add/modify an agent
(S3), a plugin skill (S4), a store function (S5), an API route (S6), onboard a target repo (S7),
refresh the graph (S8), write a spec (S9), verify (S10), add a cloud adapter (S11)."
Replace with: "Other recurring procedures are S3–S11 in the [skills handbook](docs/constitution/product/skills-handbook.md)."
Why safe: §3.1 item 4 already names "S1–S11"; the handbook owns the list.

### 1.5 §2 lines ~40–44 — phase-d/01 example → cut the example, keep the rule
Remove from: "…and a task file may itself be split when its spec says so (phase-d/01's task 01 is
explicitly **two** sessions: Alembic adoption first, verified against the baseline, *then* tables +
scoping)."
After: "…and a task file may itself be split when its spec says so."
Why safe: the split rule is stated in phase-d/01 `tasks/01:8` itself ("Split this into two
sessions"); phase-d/01 is a long-built baseline spec — a stale example.

### 1.6 §2 lines ~46–47 — history note
Remove: "(2026-09-05; phase-d/17 and phase-d/18 are the first)".
After: "**A spec may group its task files into named sessions.**"
Why safe: pure history narration; the rule stands.

### 1.7 §2.4 bullet ~193–195 — D-chain pointer
Remove: "- **The vision's document layer is built as a fifteen-unit chain** (D1–D15, specs
`phase-d/10`–`23`) — the full map, ADR links and the *Still absent* list live in §8 *What is
settled*. If a request sounds like the document graph, read the unit catalog before assuming any
part of it is unbuilt *or* built."
Replace with: "- If a request sounds like the document graph, read the unit catalog before assuming
any part of it is unbuilt *or* built — the D1–D15 map and its *Still absent* list live in §8 *What
is settled*."
Why safe: §8's bullet (lines ~498–509) carries the full chain with spec links; this was a pointer
that restated the summary.

### 1.8 §8 private-repo bullet ~458–464 — cut history, keep settled facts
Remove: "…A live private-repo clone remains the one unverified step. `github_app.py::get_installation_token`
has been wired in since X3 (`git_credentials.py::_github_adapter`); what was absent — installing
the App from the web app, one VyomGrid-owned App with a per-connection installation id — is unit X1
(spec phase-b/38, ADR 0127/0128)."
After: "…A live private-repo clone remains the one unverified step. Installing the App from the web
app — one VyomGrid-owned App, per-connection installation id — is unit X1 (spec phase-b/38, ADR
0127/0128)."
Why safe: the dropped wiring detail lives in `map/01:222` and `map/02:53` (verified); the "wired in
since X3" narration is history. Keep the date out; ADRs/ledgers own dates.

### 1.9 §3.3 lines ~233–240 — escalation protocol → pointer (keep the heading)
`guardrails.md:79–86` is a verbatim copy of this section (verified) and guardrails.md is the
declared source of truth (§3.2). Replace §3.3's body with:
"### 3.3 Escalation protocol

When a task appears to require a **Never Do** or an unresolved **Ask First**: follow
[guardrails.md](docs/constitution/product/guardrails.md) § Escalation protocol — stop before the
boundary, do the part that doesn't cross it, name the rule and evidence, and record an ADR when
the rule was seam-shaped (K1/N9)."
Keep the `### 3.3` heading exactly (anchors). Do NOT cut guardrails.md's copy.

### 1.10 §3.1 line ~209 and §3.2 lines ~222–224 — stale ProductRules-parse claim (pairs with Batch 4)
Line 209: drop "(also the file `agent_core/context/codebase_map.py::ProductRules` parses)".
§3.2: replace "`product-rules.md` §6 carries a binding summary because
`agent_core/context/codebase_map.py::ProductRules` parses that file programmatically; this file
does not restate the table — nothing here parses it, and a third copy would drift."
with: "`product-rules.md` §6 carries a binding summary that agents read whole as prompt context;
this file does not restate the table — a third copy would drift. (The machine-read surface is the
materialized repo profile, ADR 0097 §3.)"
Why safe: the parser reads `.sdlc-agent*/AGENTS.md` wholesale (Batch 0.1).

**CLAUDE.md checks after this batch:** anchors §1–§10 intact (no renumbering — the §3.3 heading
survives); `python3 scripts/spec_status_rollup.py --check` exits 0; `python3
scripts/render_agent_rules.py --check` exits 0.

---

## Batch 2 — docs/status/ current-truth prose (~21 KB; generated blocks and dated entries untouched)

### 2.1 `docs/status/not-built.md` — the page's own header (lines ~34–35) says "Authority for build status is specs/README.md… one line per gap." Delete every struck-through ✅-Built row that fails that test:
- lines ~45, 46, 50, 51, 55, 59, 60: struck rows for R11, P4, P2, P7, R16, P3, phase-d/08 — full
  build narratives on closed items. Each row's content is carried by the ADR/spec it links (ADR
  0064, 0046, 0044, 0065, 0087; specs phase-b/28, /11, /13, phase-1/08, /34, phase-d/05, /08) plus
  the generated built table in specs/README.md.
- line ~54: the R12 row (narrates its whole lifecycle, ends "✅ Built 2026-09-03"). Content lives
  in ADRs 0078/0079/0080, connectors.md §R12, unit-catalog.
- line ~57: "**RCA → policy guardrail flow** | phase-3/05 — **the loop's missing feedback edge**" —
  phase-3/05 built 2026-08-24 (verified in specs/README.md:259). Delete or rewrite to "RCA →
  policy guardrail flow — built (phase-3/05)".
- lines ~63, 64, 77, 80, 61: line 63 "Still not built: correspondence edges (unit D2), staleness
  propagation (unit D3…)" → both built; rewrite to the surviving open half (sections 02/04/06/08/09
  drafting agents). Lines 64 and 77: the D4 sign-off gap stated twice → both built, delete both.
  Line 80: struck X3 row → delete. Line 61: P5 row ends "**Spec 09 / unit P5 complete.**" →
  rewrite to its open half (multi-dossier sessions) in one line.
- Keep: partially-struck rows ~48, 61's open half, 63's open half, and everything still open.

### 2.2 `docs/status/connectors.md:144–200` — the R15 section restates ADR 0083 + map/05
The section admits it: "(ADR 0083 §1, **restated here**…)". Keep the 3-line header (what it is,
spec link, ADR 0083 link) + one egress-summary sentence; delete the seven bullets (redaction list
≈ ADR 0083 §4 condition 1; `CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP=false` ≈ map/05:1099; cache
bullet ≈ ADR 0083 §4 condition 2 + map/05:1312–1338).

### 2.3 `docs/status/connectors.md:41–43, 52–62, 72–75` — A6 section ≈ ADR 0068 §1–2
Delete the "Structure"/"Trigger" paragraphs (frozen dispatch, thin adapters, lazy SDK,
push-triggered/pull-enriched, bounded enrichment, ADR 0059 topology, no poller — all in ADR 0068,
linked twice in the same section) and the correction narration at 41–43 ("the rows below were
corrected from ⬜ on 2026-09-03…"). Keep the family table (64–70) and the no-receiver/A2 pointer.

### 2.4 `docs/status/connectors.md:131–138` — self-declared-closed bullet
Delete bullet 3 of "Not yet proven" ("Three known behaviour gaps carried forward… all three since
closed…"). Keep bullets 1–2 (observability_read never live on Azure; Postgres 0032 unexercised) —
genuinely open, unique to this file (verified architecture/11 does not carry them).

### 2.5 `docs/status/backlog.md:45–64` — queue items for built units
Delete the three open "D13 session B1/B2/B3 (Mode B)" items (phase-d/22 Status: built 2026-09-06,
all six task files) and the "D14 — one execution model per agent (Mode A)" item (phase-d/24 built
2026-09-07 under ADRs 0106/0107). Do NOT touch lines ~160–171 (stale but inside the generated
index range → ADR-0051-protected; they need a dated supersede entry — add one if you want, saying
U4/phase-b/42 and the v3 items shipped).

### 2.6 `docs/status/direction-wedge.md:107–158` — the unindexed 2026-08-16 opening block
NOT a dated entry (it predates the entry index, which starts at line ~159), but treat with care.
Recommended minimal fix: insert a corrective standing header immediately before line 107 (the
backend-ui.md pattern):
"> **2026-09-17 correction:** the block below is the 2026-08-16 statement of direction, kept for
> history. The hosted web app is the product (ADR 0030/0149), all three clouds are first-class
> (ADR 0036), the six-agent loop is code-complete (CLAUDE.md §8), and the model-provider details
> below are superseded by connectors.md § Model provider. Read the dated entries below the index
> for current direction."
Then additionally delete line 108's falsified claim "no dashboard, multi-tenant billing, or hosted
orchestration required to prove the concept. The dashboard… remains the longer-term direction…
not a prerequisite" and line 149's "Not in scope yet: multi-tenant RBAC… That stays Phase 1 Spec 09
/ Phase B v2+" (both disproved by ADR 0030, entry 924–964, P7). Lines 134–139 (Fireworks mechanism)
duplicate connectors.md:11 — cut those paragraphs, but KEEP lines 141's unique "still to build"
items (per-agent model config is recorded nowhere else) — rehome them into unit-catalog.md's
"Owed chores" section if you cut them here.
Full-block deletion is PLAUSIBLE, not confirmed — the conservative header-plus-targeted-cuts above
is the confirmed-safe shape.

### 2.7 `docs/status/backend-ui.md:12` — ageing number
The standing header's correction block says "the suite is at `145 passed`" (true when written,
now 669). Change to "the suite is several times the 50 it was" — drop the absolute number so the
header stops ageing.

---

## Batch 3 — map files (~34 KB; every edge/contract cell stays)

### 3.1 `map/05-surface-map.md`
- Lines ~114, 147, 148, 149, 180, 188, 194, 195: the "Token refused (ADR 0151 §4)… 403 'Decisions
  are made in the app, not with an API token (ADR 0151 §4 §4)'… a signed-in browser session only"
  sentence is pasted verbatim in 8 route rows. Add to the §2 preamble: "Routes marked 🍪 are
  `require_cookie_decider` (ADR 0151 §4): a bearer PAT gets `403 "Decisions are made in the
  app…"` — cookie session only." Then replace each row's copy with `🍪 (ADR 0151 §4)`.
- Lines ~454–474: the block self-labels "Superseded by unit U3… describes a panel that no longer
  exists" and names `ProfileQuestion.tsx`/`ProductProfilePanel.tsx` — both deleted from the
  frontend (verified; the prose even contradicts L315 which says they're deleted). Keep two
  residual facts as one short paragraph: the enum-label fallback chain (`copy.ts::optionLabel` →
  ontology `option_labels` → `OPTION_LABEL` → raw; copy.ts:400) and the `writes_through_to:
  org_runtime_config` admin-only rule (also carried at L122).
- Lines ~899–922 (checklist paragraph): the paragraph self-labels "the rest of this paragraph is
  history" (900) and "records what it did, not what ships" (915) about the deleted
  ProductProfilePanel. Cut the deleted-panel history, the "Grouped 2026-09-10 .profile-group"
  regrouping (CSS deleted per L316), and the "npm run build + tsc + pytest pass" verification
  sentence (921–922). Keep: live copy labels (Set up/Re-scan, CHECKLIST_STEP_LABELS), D6
  prerequisites, R19 removal.
- Lines ~1447–1461 (§6.1 note blockquote): cut the R3/R1 build narration ("rows reflect the code
  after unit R3 (built 2026-08-30)…") and the "Row 1 downstream (unit R11…)" note (rows 37/38
  already encode it: L37 "parks at a `pr_review` gate — posts no PR comment"; L38 "enqueued by …
  approve/reject handlers … posts the one sticky comment"). Keep only "argv cells exercised by
  `tests/cloud_deployment/test_{github,ado_boards}_webhook.py`".
- Lines ~535–541: "Superseded, for history: the U1 tasks/02 single-table layout…" → replace with
  "(U1 `tasks/02`'s single-table layout is superseded — ADR 0129 as narrowed by ADR 0139.)"
  Survivors `isInstallUnfinished` (L300) and the OnboardingPanel note (533–534) stay.
- Lines ~955–966 (Schedules UI): cut the ~430 B E2E-criteria parenthetical (duplicates the spec's
  Evaluation Criteria; the phase-4 implementation log 2026-08-25 entry, lines 428–531, owns it).
  Keep "End-to-end verified against a real `JobWorkerPool` — see phase-4-implementation-log.md,
  2026-08-25".
- Lines ~823–841 (Activity view): cut "Live-browser verified 2026-08-26 (SSE live indicator, row
  controls, the cancel dialog, ⌘K palette…); scroll-restore was re-verified only by code path…
  Build/typecheck/pytest all pass." Keep the surface contract.
- Lines ~156 + 158: two rows for the identical `PUT /api/orgs/{org_id}/members/{user_id}`. Merge
  into one row keeping L158's fuller handler chain (`get_org_role + count_org_admins +
  set_org_role`, VD6) and body shape; carry L156's "wired into a Members role control in Settings"
  clause into the merged Notes cell.
- Lines ~855–858 (PLAUSIBLE): "RunDetail.tsx was the worst surface in the SPA: six `<details>`
  accordions whose only content was `JSON.stringify(…)`" — cut the pre-rewrite framing, keep the
  six headings (the contract).
- Line ~1112: the 330 B CBM_CACHE_DIR narration duplicates agent-context.md's 2026-09-16 entry
  (5954–6039). Keep: "Don't set `CBM_CACHE_DIR` for App Service persistence — breaks onboarding
  (2026-09-16, reverted; see agent-context.md)."

### 3.2 `map/04-data-contracts.md`
- "paired across both backends (re-exported from `db.py`)" ×5 + "(both backends)" ×23 (lines ~97–141,
  232–239, 356, 374, 607–613, 778–779, 796–797, 820, 978, 991, 1022–1023, 1310): add one §3
  preamble sentence — "Every store helper named here is paired across db_sqlite.py/db_postgres.py
  and re-exported from `db.py` unless stated otherwise." Then delete the per-row tails, KEEPING
  stated exceptions (e.g. 610–611 "the SQLite implementation lives in db_sqlite.py, not db.py").
- Lines ~215–216 vs 287, 298–299, 332, 740: "No new `approvals` column, no migration (the `type`
  set is an app-level constant)" is canonical at 215–216; cut the four restatements, keeping each
  paragraph's real payload (patch_data keys, resolvers, personas).
- Lines ~480–484 vs 683–687: `is_evidence_of_least_privilege` rule stated twice with the same
  "byte-identical on an over-privileged account" rationale. Keep the taxonomy-section copy
  (683–687); at 480–484 keep only "`_cloud_grant_body` adds the two booleans, computed by
  `is_evidence_of_least_privilege`" + link to #connector-failure-taxonomy (resolves).
- Lines ~1556–1563 (`scan_root` row): cut the UI-removal narrative ("Originally exposed as a plain-
  language… removed 2026-09-15 (user decision, Option A…)" — "scan-root-ui-review" resolves to no
  file). Replace with: "…removed from both UI pages 2026-09-15 (ADR 0139)." Keep the live contract
  (set on `POST /api/orgs/{org_id}/repos`, correctable via onboard/reindex body and
  `agent-cli --scan-root`, never from a UI page).
- Lines ~1103–1105 (PLAUSIBLE): the VD9 transition narration ("§11's next product-scoped
  derivation bumps it once… §10's row simply stops moving…") — cut; keep the standing facts (10 is
  hand-authored, 11 re-derives product-scoped). VD9 lives in ADR 0136.
- Lines ~1063–1066: keep the prompt_version numbers + cause (ADR 0143, `remote_url`/`scan_root`);
  cut the one-time "first run after that change redrafts… once; accepted, with no backfill" — the
  transition already happened and the no-backfill rule lives in ADR 0143.
- Lines ~1115–1117 (PLAUSIBLE): "Verified 2026-09-15 against a real SQLite fixture…" — session
  verification narration; cut (evidence belongs in the phase-d/28 implementation log; the
  mechanism is stated at 1016–1019).
- Lines ~1129–1131: cut "Unit D2's `section_correspondence_edges` (connection-scoped) was retired
  by revision `0041` … into `block_realizations`" — `block_realizations` (1162–1163) already says
  "Replaces `section_correspondence_edges`, generalizing Realization from one repo to many (ADR
  0093 §4)". Keep 1131–1133's live join facts (`GET /api/approvals/{id}/delta`, the §11 attach
  join).
- Lines ~1276–1279: "tasks/03 (built 2026-09-01) added the admin checklist surface
  (`Settings/ProductProfilePanel.tsx` — deleted by unit U3 on 2026-09-16, ADR 0140 §5; …)" →
  "Product shows a parts tree and a question queue instead of the former admin checklist (see
  `map/05`)."
- Lines ~834–836 vs 843–845: keep "replacing `dossier_handoffs` (revision 0042)" as provenance;
  cut the fold-in mechanics ("its rows folded in as `type='repo_handoff'`, `section_05_version`
  becoming `signed_against`") — the `signed_against` row (843–845) carries it verbatim.
- Line ~62: cut the past-producer clause "`_approve_feature_spec_build_approval` wrote it too
  until 2026-09-17, when marking a plan ready stopped enqueueing anything (ADR 0152 §4)" from the
  `enqueue_failed` row. Keep the live writer and the `apply_failed` distinction.
- 0.2 and 0.7 above are also in this file.

### 3.3 `map/01-feature-map.md`
- Line ~205 (F11 ADO-intake paragraph, 2.2 KB): fully covered by map/05 §6.1 row 3 (05:1440 —
  auth/filter/resolution-key/full argv incl. `ADO_TRIGGER_STATE`, Basic constant-time compare,
  `lookup_by_ado_project`, `get_ticket` in worker) and 03:140/03:81 (packet + yellow semantics).
  Replace with: "ADO Boards intake: `AdoBoardsWebhookHandler` (map/05 §6.1 row 3 for the full
  contract) → `plan --from-ticket`; packet/yellow semantics at 03 R4 step 0. See F4/F6 for
  write-back/PR linkage." Two facts not in §6.1 must move INTO the map/05 §6.1 row's contract cell
  first: "`TenantConfig.ado_organization` carried along for `get_ticket`" and the
  Basic-vs-HMAC rationale — add them there before cutting here.
- Lines ~341, 345, 363: the R16 AWS region multi-select change narrated 3×. Keep the Files row
  (363) as the one full copy; cut the tails of 341 and 345 to "(R16 `tasks/03` — see the Files
  row)".
- Lines ~122, 156 + 03:1256–1262: the per-clone-derivation-failure rationale ×3 (all cite ADR 0135
  §Context, which owns it). In 01:156 keep the still-true first and last sentences (nothing writes
  baseline rows; §10 hand-authored, §11 attach-to-gate), cut the "Until then (unit D1…)…" history
  block. In 01:122 cut the duplicate sentence, leave the ADR link. 03:1256–1262 (R21 intro) keeps
  its copy — it's the flow home.
- Lines ~268, 281, 295: F17/F18/F19 "Tests" rows narrate one session's verification with the stale
  "122 passed" figure (live baseline is 669). Replace each row with: "No automated tests (K7 — none
  requested); verification narration in `docs/status/phase-4-implementation-log.md`."
- Lines ~344 vs 355, 356: the T2/T3 escalation story told twice + "first LLM call reachable from
  the hosted platform" ×3 (344, 388, 03:563). Keep 344 (F21f's own row) as the full narrative;
  reduce 355/356 to file-role one-liners.
- Line ~198 vs 03:125–134: webhook deploy shape near-verbatim. Cut 03's deploy-shape sentences
  (keep its §6.1 pointer and trigger table); 01:198 keeps the wiring statement.
- Lines ~318, 333–336 vs 03:714–717: "None is a supported outcome, not an error" ×3. Keep R13b
  step 5 (03:714–717); 01:318's row cuts to "…and `None` when no grant is active (R13b step 5)";
  trim 01:333–336's duplicate sentence to a link.
- Line ~83 vs 03:84: F5 clarifying-questions row ≈ R4c (includes the verbatim "Headless / no
  `--dossier-id`: unchanged… Rounds surfaced, never capped"). Replace 01:83 with: "Opens one
  `planning_question` approval per target persona on a dossier-bound run; resolution/re-enqueue
  mechanics are R4c (03-runtime-flows.md)."
- Lines ~430–433 vs 03:312–313 + 01:302–305: "Every one is read-and-propose only; the runtime
  issues no mutating cloud/pipeline/deploy call (grep-enforced,
  `tests/agent_core/test_cloud_query_readonly.py`)" ×3. Keep 03:312–313; cut 430–433 to the one
  new fact ("All five flows now built"); trim 01:302–305 to a link.
- History snippets: 03:205 ("The hand table it replaced had drifted to 39 rows…"), 03:652–654
  ("It was a FIXED stack name until 2026-09-05…"), 03:86 ("it used to enqueue a hosted
  `agent-cli build`"), 03:82 ("before it, the identical code earned incident citations…") — cut
  the past-state clause, keep the present-tense statement and its ADR/ledger citation (ADR 0066 /
  0084 §1 / 0152 §4 / 0122 §5 respectively).
- Line ~119 vs 120: `scan_root` described in two adjacent rows — merge into 120 (the owning row);
  delete the parenthetical from 119.

### 3.4 `map/03-runtime-flows.md`
Covered inside 3.3's cross-file items (verification transcripts at 1118–1124, 1239–1248,
1333–1338, 1415–1424 → replace each with "Verified ad hoc (K7); see the phase-d/phase-b
implementation log." — the per-task entries exist at phase-d log lines 7438/7462/7620, the
phase-d/22 ledger entry at index line 29 → 5366–5455, R22's at phase-b log 9626ff. KEEP each
block's trailing "**Not verified:**" gap list) plus the deploy-shape (03:125–134), R13b
None-outcome (keep 714–717), R21 rationale (keep 1256–1262), and the four history snippets listed
above.

### 3.5 `map/02-module-graph.md` lines ~54–61
Cut the build-status narration on the ✅ rows ("✅ built for all three clouds, unit R12 (tasks/02 +
tasks/03 + tasks/04, 2026-09-03)", "UNIT R15 COMPLETE", etc.). Keep the unit id + spec link and
every edge fact. Build status is owned by the generated unit table (verified present there) and
spec Status lines.

### 3.6 `docs/roadmap/unit-catalog.md` (generated block lines ~19–89 untouched)
- Lines ~626–651: the two evidence tables of the closed 2026-09-15 cbm-stall diagnosis. Keep: the
  symptom one-liner, the built fail-fast behavior (60 s check, throwaway clone no longer calls
  list_projects, enqueue_reindex_job dedup), the upstream pointer (cbm #1953/PR #2096 not released
  — still live), and the "if the stall returns" capture instruction (659–661). Cut both evidence
  tables + refuted-hypothesis narration (full evidence: agent-context.md § 2026-09-15, per the
  pointer already at line 624).
- Lines ~442–494 (U2): cut the labelled "pre-synthesis record" (440; every question closed by
  VD1–VD12 / ADR 0134 / spec phase-b/40) and the 2026-09-14 diagnostic narration (fixed in code
  per ADR 0131, ADR 0132, commit f91e7c1). Keep ≈5 lines carrying: production not verified until
  deployed + re-scanned; default_branch stays U2's; the Alembic version_num VARCHAR(32) bug
  (Postgres never reached migration head).
- Lines ~117–133: compress the A12/A8/A9 closure paragraphs to one line each (unit, spec, pointer
  to log). A12's wiring lives at map/02:85; A8's at map/02:44 + ADR 0124. KEEP verbatim: A9's
  fixture-verification caveat (131–133) and A4's non-blocking-gate note (135–148).
- Lines ~154–166: cut "A8 / A9 emerged 2026-09-12" narration (its "read the ADR's correction notes
  before starting A9" instruction is moot — A9 is built) and the duplicate "A8 built 2026-09-13"
  note (163–166 ≈ 123–125). Fix the dangling pointer at line 125 ("See its detail entry below" —
  there is no A8 detail section).
- Lines ~251–263 ("The open chains"): all chains closed — history. Cut to one line; the live
  content (A2/A3 customer-gated, X1 milestone, R1 tasks/03 / X1 / X2 independently startable, R18
  gated on S7 usage) is already at 103–109 and 113–115/173–174.
- Lines ~197–227 (R19 prompts A–F): per-prompt boilerplate ×6 — "Do not run pytest — I will run
  and verify it myself…" (×6), "No new tests (K7)" (×6), "no migration" (×4). Hoist once into the
  section intro (after line ~192): "Every session: do not run pytest — I verify it myself; state
  pytest criteria as owed." Then cut the repeated sentences from each prompt. KEEP all
  task-specific content (R19 sessions D–F are unstarted — their prompts stay intact).
- Line ~98 vs 382–391: X1's What-is-left row duplicates its detail section — shrink the row to:
  unit, "the wedge-proven milestone", spec link, "see X1 detail below". Cut the "Unblocked
  2026-09-01…" closure history.
- Lines ~184–192: the R19 intro restates the row's ADR glosses and grouping — keep ADR links, drop
  the glosses and second grouping statement.
- Lines ~279–283 vs 595–598: the no-spec-units list twice. The "Spec mapping" section is
  canonical; cut the How-to-use copy.
- Stale numbers: lines ~285–288 ("next free Phase B number is 40" / "Phase D is 29" / "Phase 3 is
  10" — phase-b/40–43, phase-d/29–30, phase-3/10 all exist) → cut the three clauses. Lines ~536,
  567 ("Head is `0056`") → cut or update to 0057 (migration `0057_drop_execution_switches` exists,
  verified in phase-d/30's Status line); prefer cutting — the rows already say "re-check at session
  start".
- Lines ~572–577 ("Customer-driven and on-hold"): fourth repetition of the customer-gated list —
  delete the section.
- Line ~111 vs 232–237: D19's row + prompt both restate ADR 0154 §1–§3's content, and the prompt
  re-inlines CLAUDE.md §2.2 verbatim. Replace those clauses with "follow CLAUDE.md §2.2"; keep the
  unit-specific read-list (ADRs 0048/0075/0112/0135/0136/0151 §2) and the row's Done-when.

---

## Batch 4 — product constitution + specs (~7 KB)

### 4.1 `docs/constitution/product/knowledge-architecture.md`
- Lines ~27–49: §2/§3 duplicate CLAUDE.md §7 nearly verbatim (same 5-command block, same
  "~1.6k tokens" note, same query_graph example, even "…that is what makes them cheap"
  word-for-word). Replace §2 with: "Code lookup: the ranked tool order lives in CLAUDE.md §7."
  and §3 with: "Doc lookup: route via Section nodes — CLAUDE.md §7."
- Lines ~57–59: cut the drift anecdote ("The copy that used to sit here had gone stale… That is
  exactly the drift one authored copy prevents") — the lesson is ADR 0066's, already cited. Keep
  the "Moved → CLAUDE.md §6" pointer and the never-route-to-archive line.
- Line ~76: "roadmap/ — what's next, per phase" → "roadmap/ — what's next (unit-catalog.md)".

### 4.2 `docs/constitution/product/product-rules.md` ⚠️ pytest after
- Lines ~7–9: replace "This file is **machine-read**: `…ProductRules` slices it by heading and
  keyword, and falls back to the **Guardrails** section when nothing matches." with: "Read whole
  by agents as prompt context (no structural parsing); the machine-read surface is the repo
  profile that onboarding materializes (ADR 0097 §3)."
- Line ~200 (P-03 row): its "so ProductRules can slice it" premise is gone — rewrite the rationale
  cell; do NOT delete the row (it is a decision record) and do NOT touch §6's table shape or any
  heading. Then: `uv sync --extra dev --extra monitoring && uv run pytest` and report the real
  result (expect the current baseline, 669 passed).

### 4.3 `docs/constitution/product/guardrails.md:3–5`
Trim the same "machine-read" claim from the header. Do NOT touch the Always Do / Ask First / Never
Do tables, the escalation section (CLAUDE.md §3.3 now points here), or §6 of product-rules.

### 4.4 `docs/constitution/product/skills-handbook.md`
- S7 lines ~108–110: cut the "Wanted:" paragraph (the future-activities D/F vision) — it is the
  third copy of the onboarding-scope fact; P-01 in product-rules.md and product/README.md §Scope
  carry it. Keep S7's procedure sentence. Optionally add: "Onboarding does not write a
  constitution into a customer's git — decision record P-01 in product-rules.md."

### 4.5 `docs/constitution/product/README.md` (product/)
- Lines ~19–28: the Load-order list restates the file table above and CLAUDE.md §3.1. Replace
  with: "Load order = table order for a first read: guardrails → product-rules →
  knowledge-architecture → skills-handbook → map/." Keep the "Not this folder"/"Not the join"
  parts (unique) and the map-trigger sentence only if you find CLAUDE.md §3.1's copy insufficient
  (it is sufficient — CLAUDE.md is loaded every session).
- Line ~34–41 §Scope: the onboarding-scope fact is the second copy (P-01 + S7 own it) — replace
  with one line: "Onboarding does not write a constitution into a customer's git — see
  skills-handbook §S7; decision record P-01 in product-rules.md." (If you applied 4.4's optional
  line, two pointers remain plus the P-01 record — pick any two of the three homes to point, keep
  P-01.)

### 4.6 `docs/constitution/specs/README.md` (generated rows untouched)
- Lines ~212–220: cut "All 53 blocking decisions are collected in phase-d/decisions-required.md …
  Start there, not in the individual specs." and "…every Phase D spec has unresolved blocking
  decisions" — contradicted by the generated rows (28 of 30 phase-d specs ✅ Built). Replace with:
  "Spec-level decision records: phase-d/decisions-required.md (closed register)."
- Line ~86: cut "v1 and v1.5 built; governance and telemetry deferred with stated triggers." (rows
  10/11 are ✅ Built).
- Lines ~250–251: cut "01, 02, 05, 06 and 07 are built; 03 is deferred and 04 is on hold." (stale
  hand enumeration; omits 08/09/10).
- Lines ~268–269: cut "02 is decision-complete for a template-only slice, not yet built." (row 274:
  ✅ Built 2026-08-25).
- Lines ~150–158: keep the ADR-0014 sentences and the "Scope here is feature and workflow…" line;
  cut "Eight of the ten specs below are built… unit P5 … under active development …" (P5 built
  2026-08-30; there are 30 rows).
- Lines ~3–5: cut "Last reviewed: 2026-08-28 … `145 passed`" (stale stamp; the rollup --check
  enforces reconciliation mechanically).
- Lines ~27–38 (PLAUSIBLE): items 2–3 restate 99-execution-enforcement and CLAUDE.md §2 — compress
  to one line pointing at CLAUDE.md §2, but keep item 1 ("read Existing System Fit first"). Only
  defense of the current text: external coding tools that never load CLAUDE.md — if you believe
  that audience is real, keep items 2–3 too.

### 4.7 `docs/constitution/specs/phase-d/decisions-required.md` (~7.5 KB — the single biggest prose win)
- Lines ~14–85: cut all seven dated "Spec 0X's decisions were closed…" narration paragraphs. The
  "What remains per spec" table (150–160) states the same resolutions (verified: SSE at :65 ≡ :156,
  OIDC-email at :41 ≡ :159, expire-N-months at :55 ≡ :160; spec 01's closure three times). The
  ADRs (0015–0022, 0049) and each spec's §Verified Decisions own the details.
- Lines ~164–176: cut the sequencing note (open-question #20 was closed 2026-08-28 by ADR 0041 —
  verified open-questions.md:331; "all nine specs now have tasks/ files" is history). Replace with
  one line: "All nine built; phases retired by ADR 0041."
- Lines ~21–24, 92, 98, 107: cut the stale counts ("31 are resolved… ~22 genuinely local…",
  "counts unchanged" ×3). Keep one line: "Register closed — all 53 decisions resolved; per-spec
  dispositions in the table above and each spec's §Verified Decisions."
- Lines ~18, 30, 37, 44, 62: cut the six superseded progress tails ("Specs 01–04 are
  decision-complete; 05–09 are not" etc.). Keep line 76 only ("All nine Phase D specs (01–09) are
  now decision-complete").
- Line ~91: cut "D3's Mode B is blocked on D2's" (both built).

### 4.8 phase-d spec plans 12 and 24
- `phase-d/12-staleness-propagation/spec-plan.md:11`: §Start here restates VD1–VD5 clause-for-
  clause (verified line-by-line). Replace the paragraph with: "A version bump marks a ratification
  stale and opens a fresh `section_ratification` gate; the delta is a unified prose diff plus
  current correspondence artifacts; surfaced, never enforced. See VD1–VD5."
- `phase-d/24…/spec-plan.md:11`: cut the final sentence ("The change closes the defect where loop
  agents had divergent rule copies…") — restates the paragraph's first sentence.

---

## Batch 5 — architecture + vision (~28 KB)

### 5.1 `docs/vision/item-list.md` — move to archive
The whole file is a 2026-08-27-fully-superseded question list by its own banner. **This is a layer
move → run it as a `/product-change` step** (or, since you are executing directly): `git mv
docs/vision/item-list.md docs/archive/vision/item-list.md` (create the folder; check
`docs/archive/README.md`'s index and add the entry if it lists children). Leave a stub at the old
path: the banner + the banner's "where it was settled" table + "Full text moved to
[../archive/vision/item-list.md](../archive/vision/item-list.md)". Inbound link ADR 0010:75 still
resolves via the stub. Verify with `grep -rn 'vision/item-list' docs CLAUDE.md .claude`.

### 5.2 `docs/vision/future-activities.md`
- Lines ~470–483: the "Closed 2026-09-05, third session — Mode A for unit D9…" block restates ADRs
  0096–0098 §-by-§. Replace with: "Closed 2026-09-05 — unit D9's Mode A; every mechanic is carried
  by ADRs 0096–0098 and spec phase-d/18." (Session narrative: agent-context.md, linked at 427.)
- Lines ~160–176: the hosted-placement paragraph duplicates knowledge-placement.md:53–68
  (§ Hosted desk) near-verbatim. Keep ONLY the ADR 0153 staleness clause (167–171) — the one fact
  knowledge-placement lacks. Also cut the "this reverses knowledge-placement" note (174 in
  knowledge-placement already records the reversal).
- Lines ~337–349: the "What is built today" table duplicates the-product-brain.md:129–150 row for
  row. Port the one unique row (`org_runtime_config`/`org_agent_settings` — config, not knowledge)
  into the brain file's table first, then replace the section with: "What exists today: see
  [the-product-brain.md](the-product-brain.md) § What exists today." (316–318 already says "read
  that file first for the shape.")

### 5.3 `docs/vision/spec-ontology.md:228–233`
Cut "Bookending is the general shape, not two special personas…" — it re-derives product-vision §4/§5
(identical mechanism, identical two personas; the instances are in the table directly above,
210–220). Replace with: "All bookend pairs in the table above are product-vision §5's one
mechanism."

### 5.4 `docs/vision/the-product-brain.md`
- Lines ~226–229: cut "Cut: authored section→section correspondence…" — spec-ontology.md:272–277
  makes the identical ruling and owns it. Replace with: "Cut: authored correspondence — see
  spec-ontology § What ADRs 0092–0095 do."
- Add the ported `org_runtime_config` row to its "What exists today" table (from 5.2) BEFORE
  cutting future-activities' copy.

### 5.5 `docs/architecture/07-deployment-view.md`
- Lines ~27–40: cut the dated Auth0 cutover narration (tenant stood up, app cut over, VD8 backfill
  no-op). Replace with: "The dashboard has no no-login mode — `create_app` refuses to boot without
  OIDC config (02-constraints); cutover history: status/backend-ui.md § 2026-08-29; local dev:
  local-dev-auth.md." (Counterparts verified: backend-ui.md:37–38, 473–494; 02-constraints.md:11,14.)
- Lines ~72–78: cut the hosted-only restatement (11–22's blockquote declares itself "the one
  standing statement of that posture") and the enumeration of deleted X3 machinery
  (`report_over_http`, PAT export, spool, `awaiting_runtime` — phase-b log 3499–3537 owns it).
  Keep the migration fact ("both switches dropped, migration `0057`") once.
- Line ~231 (flagged follow-up, not in the confirmed set): the ~1.5 KB GitHub App identifier row
  repeats "confirmed on the settings page 2026-09-14" ×3 — trim to one confirmation note.

### 5.6 `docs/architecture/11-risks-and-technical-debt.md`
- Lines ~68–83: the resolved webhook-gate section re-tells 06 Scenario E (207–232) including the
  P7 residual verbatim (06:231–232). Replace with: "## The hosted webhook path has no HITL gate —
  RESOLVED 2026-08-31 (unit R11 / phase-b/28) — see 06-runtime-view.md Scenario E; residual P7
  tracked there." (Inbound ADR 0012:13 / ADR 0064:27 links still land on a meaningful line.)
- Lines ~43–48: "Native Claude Code skill runs don't appear in dashboard history" is false since
  ADR 0044 (2026-08-29; built per 07:52–70 and 08:126–129; closed in open-questions #9). Replace
  with one struck-through line pointing at ADR 0044, or delete the section.
- Lines ~85–95: "Rejection is terminal…" — the "not yet built" half is stale (06:276–281 and
  blocks/code-correction.md state the PR write-back IS built). Shrink to two lines: the still-open
  half (mark-run/regenerate — nothing else) + pointer to 06 Scenario G and approval-model.md.

### 5.7 `docs/architecture/06-runtime-view.md:286–294`
The concurrency note repeats Scenario A step 5 (33–37) and the RepoLock/JobWorkerPool semantics
(05:90, 08:139–164 — which it links). Replace with: "Approve no longer applies server-side (ADR
0153 §4 — Scenario A step 5); RepoLock/JobWorkerPool semantics: 05 § Level 2a and 08."

### 5.8 `docs/architecture/05-building-block-view.md:101–105`
The deterministic/LLM split ≈ 08:131–137 (fuller: adds the eval-split and "any future score" rule).
Replace with one line + link to 08 § Deterministic vs. LLM-generated content. Keep the glossary
"Deterministic section" entry.

### 5.9 `docs/architecture/04-solution-strategy.md:42–49`
"§ Why this order" restates 01:36–41 and re-derives the why product-vision §8 owns. Replace with:
"Why this order: see 01-introduction-and-goals.md § Why this, not the broader platform first."

### 5.10 Stale facts (pairs with 5.6's ADR-0044 cluster)
- `02-constraints.md:14` tail: cut "The execution runtime's mid-run reporting for native skill runs
  is still tracked separately (unit P2)." (P2 delivered 2026-08-29.)
- `10-quality-requirements.md:49` (Q13): flip ⬜ → ✅ with "via `POST /api/runs`, ADR 0044."

---

## Batch 6 — product/ + help/ (~11.8 KB)

### 6.1 `docs/product/hitl-decision-model.md`
- Lines ~148–189: the "Update 2026-09-08 — rows 2, 3 and 6 are decided…" block tells the D16/D17
  story a third time (rows 24/25/28/35 all "✅ built"; correction block 88–97). Its three unique
  rationale sentences live in ADR 0108:125–129, ADR 0109:39, ADR 0108:225 (grep-verified).
  Replace the whole block with: "**Update 2026-09-08 — rows 2, 3, 6 and 13 built** (units D16/D17,
  [ADR 0108](…) / [ADR 0109](…); details in the rows above and those ADRs)."
- Lines ~50–57: "**Decided 2026-08-22, not yet built:** … Blocked on dashboard auth" — doubly
  stale (ADR 0012's own header: built, unit R11, 2026-08-31; dashboard auth resolved 2026-08-23 by
  phase-d/01 / ADR 0026). Replace with: "**Hosted tenants get the same gates** — built (unit R11,
  2026-08-31, [ADR 0012](…)): a hosted run pauses on the same dashboard approvals a local run
  does."

### 6.2 `docs/product/approval-model.md:125–147`
Delete the "Updated 2026-09-08 — `planning_question` is built…" paragraph — the gate-types table
rows above (105–115) already carry ✅ built + unit + spec + ADR, and the "frozen, deterministic,
over-inclusive… ADR 0104 §1 forbids" sentence appears here, in row 111, AND in
hitl-decision-model.md:171–173. No after-text needed.

### 6.3 `docs/product/personas.md:81–105`
Delete both stacked update blockquotes ("Update 2026-09-08 — units D16 and D17 are built…" and
"Decided 2026-09-08 — three personas gain a decision point…") — the roster rows (69/70/74/76) are
the truth and the block itself concedes "The roster's Status column is what is true." The routing
detail is hitl row 3; the ux_intent-vs-ui_review distinction is roster row 74 + hitl row 6.

### 6.4 `docs/help/onboarding.md`
- Lines ~1170–1181 (FAQ): cut the permission-prose paragraphs that duplicate the per-cloud
  sections ("broad managed read-all policies are rejected" ≈ AWS 381–385 + GCP 531–533; the
  "pipeline row is AWS-only" paragraph ≈ GCP 540–543). Keep the cross-cloud table (1164–1168) +
  one line: "Broad read-all policies are rejected (see each cloud's section in Step 3); the
  pipeline row is AWS-only — see the GCP section."
- Lines ~275–285 (Step-3 blockquote): trim the two per-cloud sentences (GCP echo-paste ≈ 718–722;
  AWS region multi-select ≈ 503–505). Keep the panel philosophy, "show me exactly what this runs",
  and the hand-off link.
- Lines ~14–17: delete the "**Shipped 2026-09-17:** …" changelog note — the page header says it
  describes today, and the body states the hosted-only behavior four times (33–34, 64–66,
  194–195, 962–963).

### 6.5 `docs/help/connect-your-repo-and-cloud.md:15–17`
Same "Shipped 2026-09-17" note → delete (body states it at 16–17, 51–52).

### 6.6 `docs/help/connector-experience-playbook.md`
- Lines ~91–103: the three struck §2 bullets duplicate their §6 entries. Replace each with one
  line, e.g. "- ~~No evidence panel~~ — **built** (R14 `tasks/03`; §6 item 5)." (quick-create → §6
  item 9; SERVICE_DISABLED → §6 item 6). Keep the four live-gap bullets (87–90, 100–101, 104–105)
  untouched.
- Lines ~383–386 (§7 Q1 "Original reasoning"): near-verbatim copy of aws-cloud-connect-field-record.md:389–393.
  Keep the closed/built sentence + ADR 0084 link; end with "(original reasoning: [AWS field
  record](aws-cloud-connect-field-record.md) §6 Q1)."
- Line ~73: the "Uploaded" row's parenthetical file list duplicates the §1.1 Data Custody Matrix
  row (118, fuller). Replace with: "…a **verbatim copy of your existing documentation** (exact
  file list in the Data Custody Matrix, §1.1), and **progress status**. **Never your source code
  or secrets.**"

---

## Batch 7 — .claude/skills/ (~2.9 KB)

Frontmatter `description` is untouchable everywhere (K5 trigger contract). All findings CONFIRMED.

### 7.1 `.claude/skills/README.md`
- Lines ~226–232: the off-loop trigger lists are stated twice (Cadence table rows 283–284 carry
  them verbatim). Replace the paragraph with: "`prompt-budget-review` and `ui-ux-review` sit
  outside this loop — periodic, not diff-driven (cadence table below): a day's diff is the wrong
  trigger; both go wrong by accumulation, not by the edit in front of you."
- Lines ~286–289: delete "architecture-review is the periodic one…" (fourth restatement: L112–114,
  L262–264, L280). Append one sentence to L280's rationale: "Running step 0 only after a refactor
  loses the backward half's value."
- Lines ~76–80 (rule 11 tail): cut the history clause ("…because the most destructive output… while
  each skill was left to invent its own bar"). Replace with: "**This is a shared rule, not
  `eod-review`'s** — a wrong delete proposal from `code-simplify` costs working code."

### 7.2 `eod-review/SKILL.md`
- Lines ~93–114: §4 and §5 are structurally identical "read step N's report, else mechanical
  fallback" paragraphs. Merge into "## 4. Carried-in passes — read steps 1 and 3's reports, don't
  re-derive them" with a 2-row table: | step 1 code-simplify (→ low sev) | .audit-reports/code-simplify/ |
  absent → run its §1 ladder mechanically over today's diff only, never §3/§4; mark PLAUSIBLE; say
  which BASE the missing report would have needed | · | step 3 code-docs-align (→ medium sev) |
  .audit-reports/code-docs-align/ | absent → run only its §1 mechanical signals (repo_audit
  surface refs mirror, bridge), never §2; mark PLAUSIBLE |. Keep §5's A3/diary-check paragraph
  verbatim after the table.
- Lines ~164–166: "…ground rule 10's 'no repo file is ever written' means the diary block is just
  text in the report… since this skill was never going to write it… either way." → "Only include
  the diary-entry block if the day's loop found something to change or a high/critical finding is
  open — it is text inside the report (§0), never an edit to `docs/status/agent-context.md`."
- Lines ~120–123: "Ground rule 11… It used to live here; it is now shared…" → "Ground rule 11 in
  [../README.md](../README.md): mark each finding CONFIRMED or PLAUSIBLE, drop the rest."

### 7.3 `prompt-budget-review/SKILL.md:157–164`
§3 restates its own intro (K6/K9, L11–14) + README rule 2 + rule 7. Replace with: "Never edit a
prompt or `SHARED_RULES` string (K9), a config file or model default (K6), or run
`render_agent_rules.py --write` (rule 7) — same boundary as every maintenance skill (README rule
2). Name agent key, current value, proposed value, and why."

### 7.4 `test-review/SKILL.md:20–22`
Delete "The weight half exists because the suite is large enough that the user's standing concern
is real: a test that is green but could never fail buys false confidence…" — near-verbatim of its
own frontmatter description (loaded every invocation); §0 L40–44 carries the operational
consequence.

### 7.5 `ui-ux-review/SKILL.md:156–157`
Delete §3 bullet 1 ("Edit, create, move or delete anything — rule 2…") — pure restatement of
README rule 2, linked at L8 and restated in the intro. Keep the other three bullets.

### 7.6 `code-simplify/SKILL.md:9, 18`
L9: "this skill has no `apply` mode and no review-only variant — that mode never existed" → "this
skill has no `apply` mode". L18: "— that risk is exactly why this skill never applies its own
findings" → end the sentence at "…it is a second bug."

### 7.7 `docs-truth-check/SKILL.md:10–12`
"…including the pointer-level ones an earlier version of this skill used to fix by hand — is
reported to…" → "Every drift found here is reported to `.audit-reports/docs-truth-check/<date>-<scope>.md`,
never applied."

Clean (do not touch): architecture-review, code-docs-align, docs-simplify, tech-change,
spec-readiness, product-change SKILL.md files.

---

## Final verification checklist (after all batches)

1. `python3 scripts/spec_status_rollup.py --check` → exit 0 (you edited files that feed the rollup
   indirectly; the generated blocks themselves were never touched).
2. `python3 scripts/render_agent_rules.py --check` → exit 0.
3. `python3 .claude/skills/_shared/repo_audit.py links` → no NEW broken links vs the baseline of
   37 (the cut texts were chosen so their inbound links still resolve; item-list's stub keeps ADR
   0010:75 landing).
4. `uv sync --extra dev --extra monitoring && uv run pytest` after Batch 4.2 (product-rules.md) —
   expect the current baseline (`669 passed`); report the real result.
5. `grep -rn 'BEGIN GENERATED' docs/constitution/specs/README.md docs/roadmap/unit-catalog.md
   docs/status/not-built.md` — markers still paired and untouched in every edited file.
6. Spot-read every file you edited as a critic: no sentence left half-deleted, no table with a
   dangling header, no pointer to a section you removed.
7. Close the loop: ONE dated entry in `docs/status/agent-context.md` (this is docs-lane
   maintenance; the stream ledger owns it — never also direction-wedge), listing the batches
   applied and the pytest result. Commit only if asked (K8), to `main` (N18).

## Deliberately NOT in this guide

- `docs/vision/minimum-viable-cases.md` — duplication confirmed but no unambiguous cut target.
- `architecture/07:231` GitHub App row — trim listed as a follow-up note in 5.5; apply only if you
  re-verify it first.
- The `docs/README.md:7` "dashboard-first" framing — a docs-truth-check question, not a simplify
  cut; decide it separately.
- Anything on the never-trim list (see Rules, item 2).
