# Spec Plan: The guided Product flow

**Status:** `built` · 2026-09-17 · unit U5 · tests owed by the user · sessions A–C built
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U5 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux`
**Depends on:** U2–U4 (phase-b/40–42, built) and the 2026-09-17 review's Steps 0–3 (built, `docs/status/frontend-ux.md`).
Everything they built must keep working; this spec reorganizes the page, it does not rebuild its parts.
**Governing ADR:** [0145](../../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
(read in full before any task) and [0146](../../../../decisions/0146-the-product-name-is-its-own-fact-seeded-from-the-org-name-once-renamed-by-an-admin.md) (the product name, VD14–VD15). Also binding: [0144](../../../../decisions/0144-a-derived-baseline-section-cannot-be-hand-overwritten-only-re-derived-or-instructed.md),
[0134](../../../../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md) §2/§3 (§1 superseded by 0145),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
[0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
[0140](../../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md),
[0141](../../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §3.

---

## Why this spec exists

The Product tab is a four-stage strip above eight stacked cards; sign-off happens on another page; a
derived section can be read but not corrected (ADR 0144 blocked hand edits and deferred the
alternative). The user asked for **one guided flow — connect → read → answer → review the draft →
sign off — one step at a time with a clear tick each**, and asked that anything bigger than "see the
draft, tell the AI what to change, let it update" be flagged, not built.

**Evidence gathered 2026-09-17:**

| Claim | Signal |
|---|---|
| An answered, `fact_key`-less question already reaches drafting | `agent_core/agents/product_import.py:590-593` builds `clarifications` from `list_product_questions(status="answered")` where `not fact_key`; passed to `baseline_deriver._product_input_document` (`:198`) |
| Only §01/§03/§12 read clarifications | `_product_input_document` is the 01/03/12 document; §05 uses `_roster_input_document`, §11 `_product_incident_document` — neither has the field |
| A new kind of question row needs no migration | `0056_product_questions.py:47` — `moment` is plain `Text`, no check constraint |
| Answered rows survive a re-run and a repo removal | `dismiss_product_questions_for_repo` selects `status = 'open'` only (`db_sqlite.py:3112`); no other `DELETE`/`UPDATE` on the table outside `resolve_product_question`, which also requires `status = 'open'` |
| Withdrawing an answered row needs a new store function | `resolve_product_question`'s `WHERE … AND status = 'open'` (`db_sqlite.py:3091`) |
| Send back leaves the text unchanged; no text history | `_helpers.py:3938-3948` resolves `rejected` and touches nothing else; `baseline_sections` holds one row per `(product_id, arc42_section)` with a `version` counter (`0017`, `0040`) |
| A sign-off request knows its section | `create_section_ratification_approval` stores `baseline_section_id` + `target_version` in `patch_data` (`_helpers.py:3157-3165` reads them) |
| The SPA already has the approval calls | `api.ts:844` (`/approvals/{id}/approve`), `api.ts:869` (`/approvals/{id}/reject`) |
| Out-of-date draft is derivable | `ProductQuestion.answered_at` (`types.ts:345`) and `RuntimeConfig.last_understood_at` (`types.ts:254`) are both already fetched |
| The product name is a copy nobody can change | `_helpers.py::_resolve_org_product_id` → `get_or_create_org_product_profile(name=org.name)`; no product rename route or store function exists; the parts tree root is headed with it (`Product.tsx:1886`) |
| Renaming the product is safe | `product_profiles.name` exists (`0029`, `NOT NULL`); no reference to the name in `product_import.py`, `baseline_deriver.py` or `onboarding_interview.py` — no input digest moves |
| The org rename is the pattern to mirror | `PATCH /api/orgs/{org_id}` (`_app.py:384`) trims, `422` on empty, `db.update_org_name` |
| Latest migration | `0056`. **This spec adds none.** |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **Five steps**, keys and labels: `connect` *Connect your repositories* · `read` *Read the code* · `answer` *Answer our questions* · `review` *Review what we drafted* · `signoff` *Sign it off*. `understanding.ts` derives them (still pure, still no new API field); `StageKey` and the stage list change accordingly. |
| **VD2** | **Step states** are `done` · `current` (shown as **in progress**) · `todo` (**not started**) · `blocked` · `failed`, each with an icon *and* a word (colour never alone, as today). `blocked` is added to `StageState`. A step is `blocked` only when its inputs do not exist yet — never because an earlier step is merely unfinished. |
| **VD3** | **Per-step rules.** `connect` = today's *Connected*. `read` = today's *Scanned*; `blocked` with no connection. `answer`: `blocked` until `repos.all_read` (ADR 0139 §4's existing gate on questions); `done` when no open question remains, `last_understood_at` is set, and the required profile answers are human (today's completeness rule); else `current`. `review`: `blocked` while no derived section row exists; `done` when every derived section exists **and** the draft is not out of date (VD9); else `current`. `signoff`: `blocked` while `review` is blocked; `done` = today's *Confirmed* rule unchanged (every required answer human, profile categories signed, every drafted section signed, no open question); else `current`. *Needs re-signing* stays a badge on `signoff`, never a regression (ADR 0039). |
| **VD4** | **The stepper is the page.** One vertical list; the open step is the first step that is neither `done` nor `blocked` (all done → none open); a person may open any non-blocked step. Step bodies reuse today's components: `connect` → `YourRepos` (+ its Settings link); `read` → `ProductPartsTree` + `CodeChangedBanner`; `answer` → `ProductQuestions` with `RerunUnderstanding`; `review` → `ArchitectureDescription` with `SectionTextPanel` + the note UI (VD6); `signoff` → the profile sign-off link and the inline section decisions (VD11). `ImportPanel`, `ConnectionsBetweenParts`, `BenchmarkPanel`, `ProductVisionLinks` move into one collapsed `<details>` **More about your product** after step 5. Page-level error handling from Step 1 (D1) stays. |
| **VD5** | **A note is a `product_questions` row**: `moment = "note"`, `question = "Note on section NN — <section label>"` (the text the model sees), `evidence = "arc42_section:NN"` (the machine key), `options_json = "[]"`, `source_repo_ids_json = "[]"`, `fact_key = NULL`, `status = "answered"`, `answer_text` = the note, `answered_by` = the writer, `answered_at` = now, `prompt_version = "note-v1"`. Because it is answered and has no `fact_key`, it reaches `clarifications` unchanged. **`agent_core/` is not edited.** |
| **VD6** | **Notes only on §01, §03, §12.** Step 4 shows **Suggest a change** (textarea, 1–2000 characters, trimmed) under those three sections and each section's active notes with a **Withdraw** control. §05 reads *"Changes when you re-label parts in step 2."*; §11 reads *"Changes when a repository gains an incident write-up."* No note control anywhere else, including `VisionSections.tsx`. |
| **VD7** | **Routes.** `POST /api/products/{product_id}/notes` `{arc42_section, text}` → `201` the row; `422` for a section outside `01｜03｜12` or empty / over-length text; any org member (ADR 0134 §3). `POST /api/products/{product_id}/notes/{note_id}/withdraw` → `200` the row; `404` for a row that is not an active note of this product; any org member. Listing uses the existing `GET /api/products/{product_id}/questions` with no status filter; the SPA keeps rows with `moment === "note"`. Both routes are tenant-scoped exactly as the questions routes are. |
| **VD8** | **Store.** Two new functions in **both** `db_sqlite.py` and `db_postgres.py`: `create_product_note(conn, org_id, product_id, *, arc42_section, text, answered_by)` and `withdraw_product_notes(conn, org_id, product_id, *, note_id=None, arc42_section=None, withdrawn_by)` — moves matching `moment='note' AND status='answered'` rows to `dismissed`, stamping `answered_by`/`answered_at`, returns the rows moved. Exactly one of `note_id` / `arc42_section` is given. |
| **VD9** | **"Your draft is older than your answers"**: shown on step 4 when `max(answered_at)` over every question row with `status` `answered` or `dismissed` is later than `last_understood_at`, with the admin's *Re-run understanding* beside it (the same component, not a second one). Members see who can redraft. No stored flag. |
| **VD10** | **Send back withdraws the section's notes, server-side.** In the `section_ratification` branch of the reject path, after `resolve_approval`, read `baseline_section_id` from `patch_data`, load the section, and call `withdraw_product_notes(…, arc42_section=section.arc42_section)` for the section's `product_id`. A section with no active notes is a no-op. Holds from the Inbox and from Product. No job is enqueued — redrafting stays the admin's click. |
| **VD11** | **Inline sign-off in step 5.** Each open `section_ratification` for this product renders the section label, a link back to its text in step 4, and **Sign it off** / **Send back** (reason required, as in the Inbox) calling the existing `approve` / `reject` API functions. The server's approver check is unchanged — a person who may not decide sees *"Waiting for sign-off by …"* instead of buttons. A request refused as stale-on-arrival (ADR 0047) shows the server message and **Ask again** (today's `openSectionRatification`). Sections with no open request show today's **Ask for sign-off**. `Approvals.tsx` is not edited. |
| **VD12** | **Copy after send-back with notes**: *"Sent back. Your note on this section was withdrawn — redraft to get a version without it."* plus *Re-run understanding* for an admin. The old wording is not restored and nothing claims it is. |
| **VD13** | **Skip the parts tree** (review finding P7, smallest fix — decided by the user 2026-09-17). In step 2, the first focusable element of the parts card is a link **Skip the parts tree**, hidden until it has keyboard focus and visible when it does. Activating it moves focus to the element right after the tree (step 3's row). The existing *Filter by folder path…* box (U4 VD9) stays above the tree, unchanged — it cuts the number of rows to tab through when a person wants a folder; the skip link is for passing the tree. Arrow-key-only row movement (roving tabindex) is **not** built; revisit only if a keyboard user reports the tree as a problem. ADR 0142 VD8 holds: each row's `<select>` stays an ordinary focusable control. |
| **VD14** | **Rename, server** (ADR 0146). `rename_product_profile(conn, org_id, product_profile_id, name)` in **both** `db_sqlite.py` and `db_postgres.py` (+ `db.py` dispatch), returning the updated row or `None`. Route `PATCH /api/products/{product_id}` body `{name}` → `200` the profile; name trimmed, empty → `422`; admin-only via `_require_org_admin` → member `403`; tenant-scoped like the other product routes (`404` for another org's product). Touches only `product_profiles.name` — no approval, no job, no org change. |
| **VD15** | **Rename, Product page** (ADR 0146 §3). The product name is shown at the top of the Product page, above the steps, in place of the parts tree being the only place it appears (the tree root keeps showing it). An admin sees **Rename** → an inline text field with *Save* / *Cancel*; a member sees the name only. Errors render beside the field. After saving, the page's `profile` state updates so the tree root shows the new name without a reload. `OrgSection.tsx` is not edited. |

## Out of scope — stop and say so if a diff reaches these

- Any change under `agent_core/` (drafting, input documents, interview).
- Notes on §05 or §11; a product-wide note; notes in `VisionSections.tsx`.
- Holding a redraft as a proposal; storing old section text; a new approval type.
- A stored "answers changed" flag; any migration.
- Arrow-key-only tree navigation (P7's larger fix) — only the skip link (VD13) is in.
- Tests — K7; owed and named at close, not added unless the user asks.

## Review Notes — the regressions a naive reading passes

1. **A note must never appear in "Questions for you".** The queue reads `status=open`; notes are born `answered`. Any code creating a note as `open` and answering it in a second call is wrong.
2. **Withdraw must not touch non-note rows.** `withdraw_product_notes` filters `moment='note'`; a person's answered clarifying question is never dismissed by a send-back.
3. **Both backends.** A store function in SQLite only passes local verification and breaks hosted (Postgres).
4. **The send-back withdraw runs after the approver check and the resolve**, inside the existing branch — a refused reject must withdraw nothing.
5. **Stale-on-arrival is expected, not a bug.** Redrafting after asking for sign-off moves `version`; the inline Sign button must surface the refusal and offer *Ask again*, never retry silently.
6. **`blocked` is about missing inputs.** Review stays openable while questions are open; do not re-introduce a strict sequence ADR 0145 rejected.
7. **No second Re-run control.** Step 3 and step 4 render the same `RerunUnderstanding` state (one job, one poll).
8. **Tenant scope.** Both note routes resolve the product through the caller's org exactly as the questions routes do; a note id from another org is a `404`.
9. **The skip link must move focus, not just scroll.** An `href="#…"` to an element that is not focusable scrolls the page and leaves keyboard focus inside the tree; the target needs `tabIndex={-1}` (or is itself focusable) and receives `focus()`.
10. **A product rename must not rename the org, or vice versa.** Two facts (ADR 0146 §1): the rename touches `product_profiles.name` only, and `update_org_name` stays untouched.

## Start here

Design summary confirmed by the user 2026-09-17 ("the simple one-flow version"); tests deferred by the
user — no session runs `pytest` or `vitest`, every count is **owed by the user**.

| Session | Task file | Stream | Migration | Touches |
|---|---|---|---|---|
| **A** | [tasks/01 — notes on the server, send-back withdraws them](tasks/01-notes-on-the-server.md) | `frontend-ux` | none | `db_sqlite.py`, `db_postgres.py`, `db.py`, `_app.py`, `_helpers.py` (notes + product rename) |
| **B** | [tasks/02 — five steps, the stepper becomes the page, skip the tree, rename](tasks/02-five-steps-and-the-page.md) | `frontend-ux` | none | `understanding.ts`, `Product.tsx`, `index.css` |
| **C** | [tasks/03 — note box, out-of-date signal, inline sign-off; closes the spec](tasks/03-notes-signoff-and-close.md) | `frontend-ux` | none | `api.ts`, `types.ts`, `Product.tsx` |

Strictly **A → B → C**; each closed in `docs/status/phase-b-implementation-log.md` with its criteria
verified before the next starts. Last recorded suite (Step 3, 2026-09-17): `uv run pytest` **1 failed,
668 passed, 12 skipped** (pre-existing `test_org_runtime_config.py::test_get_defaults_when_unconfigured`);
`npx vitest run` **8 files, 60 tests**. Migration head `0056` — re-check, never add one.
