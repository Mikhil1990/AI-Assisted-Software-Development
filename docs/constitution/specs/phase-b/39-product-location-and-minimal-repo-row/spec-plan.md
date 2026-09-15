# Spec Plan: The Product location, and a repo row that shows only what one repository needs

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U1 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux`
**Depends on:** nothing unbuilt. Every panel it moves, and every route it reads, exists today.
[phase-b/38](../38-connect-repo-ux-and-docs-reconcile/spec-plan.md) / X1 (the connect form, the
install return banner, *Finish installing*, the local command + token mint) is built and **must
keep working unchanged** (Review Note 1).
**Followed by:** unit **U2**, *the understanding journey* (Mode A, not specified): stages from
connected to understood, and the missing review actions this spec's evidence map names. U2 lands in
the location this spec creates. **Nothing in U1 decides or builds U2.**
**Governing ADR:** [0129](../../../../decisions/0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
(**read in full before any task**) — amends
[0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md). Also
binding: [0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
(the baseline is derived current state), [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(staleness surfaced, never enforced), [0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
(one profile per org), [0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
(baseline is product-scoped), [0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(project notes are the customer's own, unreviewed), [0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§4 (local-first stays the default), [0127](../../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
§5 (no wizard for non-GitHub providers), [0082](../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
and phase-b/32 / R14 (the visual precedent for a connect flow on this page).

**Status:** `built` · 2026-09-15 · unit U1 · built 2026-09-15 (sessions A + B, all three task files) · pytest `669 passed` at synthesis — session A and B counts not run in-session, owed by the user · stream `frontend-ux` ·
[ADR 0129](../../../../decisions/0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md), VD1–VD10 · three task files in two named sessions, no migration.

---

## Why this spec exists

On 2026-09-14 the author connected a real repository (`Mikhil1990/personalAgent`, hosted, GitHub
installation 161611809) through phase-b/38's flow. The connection worked. After that, **Settings →
Connected repos** gave no next step. Checked against the code:

| # | Observed | Verdict, with evidence |
|---|---|---|
| 1 | Product profile first: "0% of required questions answered", nowhere to answer | **Confirmed.** First child of the section ([ReposSection.tsx:112](../../../../../agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx)); the only link goes to the Inbox, and only for "awaiting your signature" ([ProductProfilePanel.tsx:128-135](../../../../../agent_monitoring/frontend/src/pages/Settings/ProductProfilePanel.tsx)). The interview's guesses are stored as `produced_by = "auto"` and deliberately do not count ([loader.py:288-292](../../../../../agent_core/ontology/loader.py)) — and no screen shows or confirms them. "Still needed" under "No required questions" comes from a **version mismatch**: the panel loads the latest question list (v2, via `fetchOntology`) but progress is scored against the profile's stored `ontology_version`. v2 made `build_and_test`'s three fields optional; a v1 profile still counts them as missing. Fixed in `tasks/01` (VD10). |
| 2 | "Callback benchmark — 0 callbacks", ADR wording | **Confirmed.** Renders whenever the fetch succeeds ([BenchmarkPanel.tsx:28-35](../../../../../agent_monitoring/frontend/src/pages/Settings/BenchmarkPanel.tsx)); the ADR text is the server's `note` ([benchmark.py:216](../../../../../agent_monitoring/benchmark.py)). |
| 3 | Branch "—", jargon buttons, no primary action | **Confirmed.** "Open Dossier" opens the *Raise a request* modal ([ReposSection.tsx:106,176](../../../../../agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx)), which the sidebar already offers. |
| 4 | Notes editor + "Before setup can succeed"; no start button | **Partly wrong.** Admins get **"Set up"** ([OnboardingPanel.tsx:220-223](../../../../../agent_monitoring/frontend/src/pages/Settings/OnboardingPanel.tsx)), hosted included — an unheaded button in a table cell above two long blocks. "deployment model B" is server copy ([_app.py `_onboarding_prerequisites`](../../../../../agent_monitoring/api/_app.py)). |
| 5 | Connect form always open | **Confirmed** ([ReposSection.tsx:206](../../../../../agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx)). |

The root is filing: three of the five blocks are product-scoped, not per-repo. ADR 0129 moves them.

---

## Evidence map — what onboarding creates today, and where it surfaces (2026-09-14)

This is the one written home of the session's map. U2 starts from it. Built ≠ shown; vision is
never counted as built.

| Artifact (plain name) | Made by | Stored | Shown | Reviewed / signed | State |
|---|---|---|---|---|---|
| Code map | `map_built` ([onboarding.py:312-324](../../../../../agent_core/agents/onboarding.py)) | `codebase-map.json` summary | counts in the checklist | nobody | built |
| Docs bridge | `docs_bridge` | temp clone (discarded on hosted) | counts | nobody | built |
| Project notes (AGENTS.md, repo profile) | `draft_repo_profile` — hosted only, only when empty ([cli/onboard.py:372](../../../../../agent_core/cli/onboard.py)); or template / skip | `repo_connections.repo_profile` | editor, Settings | nobody, by design (ADR 0096 §5) | built |
| Architecture description (baseline §01/03/12) | `derive_baseline` — **fails the onboard without model credentials** ([onboarding.py:370-375](../../../../../agent_core/agents/onboarding.py)) | `baseline_sections`, product-scoped | `BaselinePanel`, under every repo row | `section_ratification` in the Inbox — **but nothing opens it for a derived section**; only Vision Sections and the staleness re-gate call it | built; **no entry point to sign** |
| Product profile | `interview`, best-effort | `product_profiles` + answers | `ProductProfilePanel` | `profile_ratification` per category, auto-opened once complete ([_app.py:3083](../../../../../agent_monitoring/api/_app.py)); **no screen to answer or confirm** | built; **no entry point to answer** |
| Documentation mirror | `mirror_docs` | `doc_mirror_files` | **not shown** (API only) | nobody | built, unread by design (ADR 0075) |
| Compiled skills | `compiled_skills` — **not on the hosted path** ([onboarding.py:238-240](../../../../../agent_core/agents/onboarding.py)) | `.sdlc-agent*/` in a local checkout | not shown | nobody | built, local only |
| Wiki pages | seeds + compile after work (D18) | `wiki_pages` | **not shown** (API only) | admin edit, no approval | built |
| Blocks, seams, realizations (the brain) | `import-product` — **not part of onboarding** | product tables | only inside a feature ([Dossier.tsx:602-684](../../../../../agent_monitoring/frontend/src/pages/Dossier.tsx)) | conflicts stop for a human; **no screen** | built; no UI entry point |
| Rework tracker (callback benchmark) | computed per load | not stored | Settings | gates nothing | built; meaningless before a feature closes |
| Feature (dossier) → request → hand-offs (packets) | a person raising a request | dossiers, packets | Feature page, Inbox | persona gates | built — *uses* understanding |
| Sections 02/04/06/08/09 drafting; brain proven on a customer product | — | — | — | — | **vision only** |

Order onboarding runs today: repo reachable → notes materialized → map → docs bridge → [skills, local
only] → baseline (hard) → interview → mirror → draft notes (hosted, if empty) → notes checks. The
checklist labels four of these ([OnboardingPanel.tsx:115-120](../../../../../agent_monitoring/frontend/src/pages/Settings/OnboardingPanel.tsx)).

---

## Verified Decisions

**VD1 — Two units; this spec is the first.** U1 = the Product location plus a minimal repo row, using
fields and routes that exist. U2 = the journey (stages, "done" per stage, the missing review actions).
Recorded in the catalog. A task that adds a stage model, a new API field, or a sign-off button is doing
U2.

**VD2 — Product is a shell location.** ADR 0129. Route `/orgs/:orgId/product`; nav order Inbox ·
Activity · Product · Agents · Sessions · Settings. Same for every member; admin controls stay admin-gated.
Rejected alternatives (reorder Settings; per-repo page; under Activity) are in the ADR.

**VD3 — What moves to Product:** `ProductProfilePanel`, the architecture description (read from the
product route `GET /api/products/{id}/baseline`, not once per repo), the rework tracker, and a link to
product vision for each connected repo (the existing `repos/:repoId/vision-sections` route — unchanged).
*(2026-09-16: the per-repo link is superseded by [ADR 0138](../../../../decisions/0138-the-product-page-shows-one-product-vision-link-not-one-per-repo.md) — one link, same route.)*
`BaselinePanel` and `BenchmarkPanel` leave `ReposSection`.

**VD4 — The repo row separates *Needed* from *Extras*.** Needed = `repo_reachable`, `map_built`,
`derive_baseline` — the three steps that fail an onboard today. Extras, labelled "never blocks setup" =
`repo_profile`, `docs_bridge`, `interview`, `mirror_docs`, `draft_repo_profile`, `compiled_skills`,
`repo_profile_contradiction`, `repo_profile_growth`, `repo_profile_check`. An Extra that did not run is
not listed. The prerequisites list moves behind a **"Why did this fail?"** disclosure, rendered only
when a Needed step is in error. This mirrors what the code already enforces; no backend behavior changes.

**VD5 — The row's primary action is Set up / Re-scan** (existing handler, existing routes), rendered
as the row's primary button for admins. *Finish installing* keeps precedence when the install is not
finished (phase-b/38).

**VD6 — Plain names, on every visible surface.** Display strings only; code identifiers, routes, API
fields, approval type keys and DB names are unchanged.

| Was | Now |
|---|---|
| Open Dossier (row button) | removed — the sidebar's *Raise a request* is the one entry |
| Dossier / Feature Dossier (visible text) | **Feature** |
| Vision Sections | **Product vision** — "for a product you haven't built yet" |
| Architecture baseline · "arc42 §NN" · observed / ratified | **Architecture description** · `ARC42_SECTION_LABEL` titles ([copy.ts:74](../../../../../agent_monitoring/frontend/src/copy.ts)) · **draft / signed** |
| Product profile | unchanged, subtitle "questions about your product" |
| Callback benchmark | **Rework tracker** — "how often finished features came back with questions"; hidden until `per_feature` is non-empty; the server `note` is not rendered |
| "deployment model B, no cloud" (server prerequisite copy) | "default settings, no cloud connected" |
| Set up / Re-scan | unchanged |
| Packets (future) | Hand-offs — not on U1's screens; recorded for consistency |

**VD7 — The connect form collapses once a repo exists** behind a "Connect another repo" button; with
zero repos it renders open, as today. The phase-b/38 return banner lives in `ReposSection`, not the form,
and is untouched.

**VD8 — The product profile says plainly what it cannot do yet.** One line: answers are filled in
when setup runs, and answering from this screen is not built yet. No answer form, no confirm control
(both U2).

**VD10 — The profile panel reads one questionnaire version.** The question list is fetched at the profile's own `ontology_version`, the same version completeness uses. Moving old v1 profiles to v2 is **not** in U1 (it changes which questions are required) — U2 decides it.
*Correction 2026-09-14 (session A, user-confirmed; evidence: `frontend-ux.md` § Production diagnostic, row 1):* the decision stands, its stated reason did not. `GET /api/ontology` with no `version` loads **v1** (`loader.py` `_artifact_path`), not v2; new profiles are created at v2 (`_app.py` `CURRENT_ONTOLOGY_VERSION`). So the mismatch hits **new v2 profiles** rendered against v1, and a v1 profile (the author's org) shows no visible change from the fix. Row 1 of *Why this spec exists* carries the old reading.

**VD9 — Docs and map rows.** `docs/help/connect-your-repo-and-cloud.md` and `onboarding.md` gain the
Product location and "what happens after you connect"; regenerate with
`uv run python scripts/render_help_docs.py --write` (never hand-edit `helpContent.generated.ts`).
`map/05-surface-map.md` (nav sentence + new SPA route), `map/04-data-contracts.md:1371` ("four
top-level links"), `docs/status/backend-ui.md`'s Settings description. No new help page — the evidence
map above is engineer-facing and lives here once.

---

## Start here

| Session | Task files | Why grouped | Migration |
|---|---|---|---|
| **A — the Product location** | `tasks/01` | New route + nav link + moved panels. Verifiable on its own: Settings still works, Product renders. | none |
| **B — the repo row and the words** | `tasks/02`, `tasks/03` | The slimmed row and the rename sweep touch the same files and the same strings; the help pages describe the result of both. | none |

**Test baseline:** `669 passed` (pytest) at synthesis; frontend `npx vitest run` — record the count
before the first edit. Run both before every session; report a differing count, don't absorb it.
Verify `tasks/01`'s Evaluation Criteria in full before `tasks/02` starts.

---

## Review Notes

1. **Do not break phase-b/38.** The `?github_install=connected&repo=` return banner, *install not
   finished* + *Finish installing*, `LocalTokenMint`, and the local command must render exactly as
   before. Collapsing the connect form must not hide the banner or the resume button.
2. **Do not bury local mode.** The local command and token mint stay visible in the row, never inside
   the "Why did this fail?" disclosure. Local-first is the default posture (ADR 0070 §4).
3. **No wizard for non-GitHub providers** (ADR 0127 §5). The collapsed form expands into the same form.
4. **Never present vision-only or unshown artifacts as built.** No empty "Documentation mirror",
   "Wiki", "Blocks" or "Sections 02–09" cards on Product. An empty-but-present card reads as progress.
5. **Only humans ratify.** Nothing on Product signs, confirms or auto-approves anything; "signed"
   renders only for a `ratified` row. Staleness stays a badge, never a block (ADR 0039).
6. **The architecture description is product-scoped.** Rendering it once per repo, or from the
   per-repo route in a loop, recreates the defect.
7. **The rename is display-only.** A diff that renames a type, a route, a query key or an approval
   `type` value has overshot VD6 — `git diff` on `api.ts`/`types.ts` identifiers must be empty of it.
8. **Existing tests may assert old strings** (`Dossier.test.tsx` renders "Feature Dossier";
   `Nav.test.tsx`). Updating an assertion to the new copy is required, not new coverage — say so in the
   log; adding new tests still needs the user's yes (K7).
9. **"Needed" must match the code, not intuition.** If `onboarding.py` changes which steps raise before
   this is built, re-read it; the list in VD4 is a snapshot of 2026-09-14.
