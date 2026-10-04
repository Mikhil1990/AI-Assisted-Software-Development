# Spec Plan: Retire the web app's brain-claim check and drop its stored marks

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U51** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0254](../../../../decisions/0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md) (supersedes 0234 §1–§3 and 0236; amends 0237 §3, 0244 §6, 0251 §6) ·
builds on [0252](../../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §3 (the code check moves to local Mode A).
**Status:** `partial` · 2026-10-04 · unit U51 · session A built 2026-10-04, uncommitted (`tasks/01` + `tasks/02`; migration 0071 drop; one test file deleted, owner-approved; no new test). Verified on scratch SQLite: migration round trip, ratified count equal, scratch `onboard-repo` exit 0 with repo docs and no `brain_claims` step, close card without `claim_checks`, `npm run build` 0, old close card renders in a browser. **Not verified:** Postgres (store functions removed from both backends, no live run), the deploy (the owner's), and `tasks/02` criterion 5 as written (its grep still names request 05's verbatim records, two dated ledgers and this unit's own catalog rows — none editable). Flips to `built` after the owner's deploy
**Request:** none — the ADR 0209 §1 exception (ADR 0252 §11).

Third of four: [92](../92-design-ends-with-an-evidence-page/spec-plan.md) → [93](../93-local-claude-code-mode-a-and-the-build-record/spec-plan.md) → **94** → [95](../95-the-close-writes-brain-cards-only-from-code-and-dates-each-check/spec-plan.md).

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-remove-the-check-from-the-server-and-drop-the-table.md) → [`tasks/02`](tasks/02-remove-the-panel-help-and-map-rows.md) | `0071` (drop `section_claim_checks`) | no code path, route, screen, config key, help text or map row refers to the claim check; setup, understanding, close and the sign-off cards work as before minus the marks |

One session, both tasks, because removing the routes without the panel leaves the panel calling a dead route.
`tasks/01`'s criteria are verified in full before `tasks/02` starts. **Do not deploy between the two tasks.**
**Lands after** spec 93. It can be built before spec 93 is released; nothing in 94 depends on the plugin.
**Test baseline:** 691 − the tests in the deleted file. No new test (K7).

---

## Problem

`agent_core/brain_claims.py` checks brain claims in sections 01, 03, 12 (and 09) against repo docs. Its verdict on
the same claim flipped four times in three days, and false flags sent signatures back
(`agent_core/brain_claims.py:509-551`). ADR 0254 retires it. It reaches:

| Where | What |
|---|---|
| Agent | `agent_core/brain_claims.py`; prompts `agent_core/prompts/brain_claims/` |
| Callers | `agent_core/cli/onboard.py:508-542` (setup and re-read; also `:1090-1100` understanding), `agent_core/close_proposals.py:13, 21, 124-134`, `agent_core/cli/close_update.py:318`, docstring `agent_core/cli/audit.py:200` |
| Routes | `GET /api/products/{id}/baseline/{section}` `claim_checks` field (`_app.py:2950-2978`); `POST …/claim-actions` (`_app.py:2980-3093`); close approve copies marks (`_helpers.py:5277-5289`) |
| Store | `insert/get_latest/get/set_section_claim_check(s)` in `db_sqlite.py:5472-5540`, `db_postgres.py:5368-5440`, `db.py:210-213, 475-478`; table from migration 0069 |
| SPA | `components/ClaimChecksPanel.tsx`; `pages/Approvals.tsx:270-299, 997-1009`; `api.ts:512-522, 783-830`; `copy.ts:461` |
| Config | `brain_claims` agent key in `config/local.json`, `config/config.example.json` |
| Docs | map/01 F24 rows (`:405-414`, `:426`), map/03 (`:1646-1658`), map/04 (`:1643-1659`), map/05 (`:109-110`); help `docs/help/roles-and-reviews.md:263-269` |
| Test | `tests/test_brain_claims_leave_sections_alone.py` |

---

## Decisions Required Before Implementation

All closed 2026-10-04.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Retire the check~~ | ~~owner D6 (confirmed 2026-10-04) → ADR 0254 §1~~ |
| ~~2~~ | ~~Drop or keep the stored rows~~ | ~~owner Q4 → ADR 0254 §2 → VD2~~ |

---

## Verified Decisions

**VD1 — everything in the Problem table goes.** Total removal, no feature flag, no dormant code.
- The onboarding progress step `brain_claims` is no longer emitted. `cmd_onboard_repo`'s exit code depends only on
  `repo_docs_error` (`onboard.py:542`).
- The close keeps proposing for all of `CANDIDATE_SECTIONS`; `_CHECKED_SECTIONS` and the per-proposal check go.
- A close card's `close_proposal` no longer carries `claim_checks`.

**VD2 — migration `0071_drop_section_claim_checks`.** `upgrade` drops `section_claim_checks`. `downgrade`
recreates it exactly as 0069 created it (empty). `down_revision = "0070_withdraw_pending_drift_checks"`.

**VD3 — open cards that already carry marks.** A pending close card or sign-off card created before the deploy
may still hold `claim_checks` in its stored `patch_data`. The SPA stops rendering them, and no route reads them.
The stored JSON is left as is: nothing rewrites approvals.

**VD4 — no signature returns** (ADR 0254 §5). Nothing in this spec marks a signature stale or opens a card.

**VD5 — config.** The `brain_claims` key is removed from both config files. ADR 0116's class table is
append-only and is not edited; ADR 0254 records the retirement.

**VD6 — the help question** "Why are some lines flagged on a sign-off card?" is removed. Spec 95 adds the
"checked against code" text.

---

## What stays unchanged, and how it is proven

| Unchanged | Proof |
|---|---|
| Setup and re-read finish and write repo docs | a scratch `onboard-repo` on a fixture checkout exits 0 with repo docs written (`tasks/01` criterion 4) |
| The close proposes for 01, 02, 03, 04, 06, 08, 12 | `CANDIDATE_SECTIONS` unchanged (`tasks/01` criterion 5) |
| Section read route returns the section | `GET …/baseline/03` returns 200 with the same keys minus `claim_checks` (`tasks/01` criterion 6) |
| Sign-off cards, close cards, Inbox one row per request (ADR 0211) | `tasks/02` criteria 2–3 |
| No signature becomes stale | count of `ratified` sections before/after the migration on a scratch DB is equal (`tasks/01` criterion 3) |

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **Removing the route but not the panel.** The card calls a 404. Both tasks run in one session; no deploy between.
2. **Leaving `claim_checks` in the close card payload** because a test or the SPA still reads it. It must be gone
   from `close_update.py:318` and from `api.ts`'s types.
3. **The onboarding exit code** still returning 1 for a missing `brain_claims` step. It must depend on repo docs only.
4. **Dropping the table with no downgrade.** The downgrade must recreate 0069's table.
5. **Postgres left behind.** The store functions go from `db_postgres.py` too, and `db.py` stops exporting them.
6. **A dangling import.** `grep -rn "brain_claims" agent_core agent_monitoring` must print nothing (excluding
   migrations 0069/0070).
7. **Touching the ADR 0171 audit.** `agent_core/cli/audit.py` changes only its docstring.

---

## Constitutional Alignment — contradiction check (2026-10-04)

| Decision | ADR touched | How |
|---|---|---|
| VD1 | ADR 0234 §1–§3, 0236 superseded; 0237 §3, 0244 §6, 0251 §6 amended | by ADR 0254 |
| VD2 | ADR 0254 §2 | one migration, reversible schema |
| VD4 | ADR 0035, 0039 | no signature returns, nothing blocks |
| VD5 | ADR 0116 (append-only) | config only; recorded in ADR 0254 |

Guardrails: K6 (config change approved by ADR 0254), K7 (deleting a test as part of an approved removal; no test
added), K8, N2, N17.
