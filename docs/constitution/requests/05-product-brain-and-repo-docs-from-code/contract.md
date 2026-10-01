# Contract — request 05

The 2026-09-30 discovery session recorded the product-shape decisions as ADRs
[0231](../../../decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md)–[0235](../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md)
and split the work into units U41 → U42 → U43. Each unit's own Mode A session writes its steps and
acceptance rows here, one unit at a time, following [the template](../_template/contract.md). U41's
rows were recorded in its spec ([phase-b/84](../../specs/phase-b/84-repo-docs-from-the-code/spec-plan.md))
before this file carried unit rows. U43 + D19 rows are the last section below.

## U42 — the brain checked against the code

**Date:** 2026-09-30 · **Statements covered:** #30–#37 (all dispositioned in statements.md) ·
**Spec:** [phase-b/85](../../specs/phase-b/85-the-brain-checked-against-the-code/spec-plan.md)

### Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | The acceptance case is "pause and exclusions live in one place" flagged not found in code; EventSink itself is marked found | #30; evidence § U42 sweep (EventSink exists at `5b9fd8a`) | Flag the whole EventSink entry — false at HEAD, trains false alarms | ADR 0236 §1 |
| C2 | Code checks names, routes and env vars against verified repo-docs links. AI judges where/how claims only by citing repo-docs lines, and code verifies the citations. Three marks: found / not found / not checked | #31; evidence (a): the audit extractor drops claims with no literal | A code-only keyword rule — false alarms on common words | ADR 0236 §2 |
| C3 | Marks live in a new table keyed by section version (migration 0069), read through the card's existing section lookup | #32; evidence: gates opened inside drafting | Gate `patch_data` (needs a staleness edit); `wiki_pages` cache (leaks into wiki readers) | VD |
| C4 | The check is its own step after the repo docs are written: end of setup, end of Re-run understanding | #33; evidence: drafts precede docs on a first read | Check when the card opens — slow, failure on the card | VD |
| C5 | No ship-time job. The next understanding run checks unchecked versions, and a signature made before its flags returns as needs re-signing through the stale-signature store calls | #34 | Operator command; deploy step | ADR 0236 §3 |
| C6 | Keep as a plan / remove is applied by code through the change-list applier, in one submit and one new version, which is then signed | #35; evidence: no human text-edit path exists | Record only, next redraft honours it; flags with no buttons | ADR 0236 §4 |
| C7 | Model key `brain_claims` (class B); added field `claim_checks` + route `claim-actions`; one test `tests/test_brain_claims_leave_sections_alone.py` | #36 (K6, K3, K7) | Reuse `audit_promises` (couples the audit's tuning to this check) | VD |

### Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/85 `tasks/01` | where the marks are kept | 1 | Table `section_claim_checks` exists on SQLite; its 4 store functions are on both backends; tenant-scoped | `tasks/01` criteria 1–3 |
| phase-b/85 `tasks/02` | "anything the code doesn't back is flagged" | 2 | On personalAgent `5b9fd8a`, §12's `EventSink` is found with its link, and the pause/exclusions claim is not found citing the collector/mapper lines | `tasks/02` criterion 2 (real key) |
| | | 3 | No false alarm: at least one other backed claim is found; every other not-found is shown to be unbacked | `tasks/02` criterion 3 |
| | | 4 | A failed or cut-off check writes no marks and exits 1; nothing reads as "all found" | `tasks/02` criterion 7 |
| | | 5 | Section rows and approvals are byte-identical after a check | `tasks/02` criterion 10 |
| phase-b/85 `tasks/03` | "the EventSink §12 re-check" | 6 | A §12 signature made before the flags becomes stale with exactly 1 new card for the same person; re-running changes nothing; an all-found section keeps its signature | `tasks/03` criteria 1–4 |
| | | 7 | The request page and who-to-ask are unchanged; a digest-matched redraft still writes nothing | `tasks/03` criteria 5–6; `uv run pytest tests/test_brain_claims_leave_sections_alone.py -q` → `1 passed` |
| phase-b/85 `tasks/04` | "flagged before I sign" | 8 | The sign-off card shows the flags above the section text; Approve stays enabled; the Dossier/request page is unchanged | `tasks/04` criteria 3, 5, 6 |
| phase-b/85 `tasks/05` | the signer decides | 9 | One Apply makes one new version, withdraws the old card, opens one new card, and makes no model call | `tasks/05` criterion 1 |
| demo | the scenario | 10 | On app.vyomgrid.com after a deploy the owner asks for: admin clicks Re-run understanding on personalAgent; §12 shows Needs re-signing; its card flags the "one place" claim and shows EventSink found | owner demo (Walk: admin, the EventSink §12 re-check) |

### Out of scope

- Sections 05 and 11 — §05 parts come from U41's folder pages; §11 is incident evidence.
- Which later steps read the marks — Section B (ADR 0231 §5).
- Checking a close-time update — U43 with D19 decides whether its close pass calls the check.
- A Postgres run of `0069` — the owner's own harness (as U41 VD21).

## U43 + D19 — a shipped feature updates only what it changed

**Date:** 2026-09-30 · **Statements covered:** #44–#48 (dispositioned at read-back) ·
**Spec:** [phase-b/86](../../specs/phase-b/86-a-shipped-feature-updates-only-what-it-changed/spec-plan.md)
(ADR 0154 §4's four items and ADR 0235's open items; ADR 0154 §1–§3 and ADR 0235 §1–§5 are not re-decided)

### Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | "Shipped" = the closing `feature_scope` go/no-go approved. Kill, the admin's close-without-shipping, and recycle update nothing | ADR 0235 §1; only that branch writes `closed` (`agent_monitoring/api/_helpers.py:4879-4898`), labelled "shipped" in the decision record (`:7491`); the hand-close route is "Close a request by hand without shipping it" (`api/_app.py:5344`) | Any terminal close — a hand-close is by definition not shipped | VD |
| C2 | The close enqueues one `agent-cli close-update --org-id <org> --dossier-id <id>` job from `_approve_dossier_gate`, right after the `closed` experience entry, in its own try/except. `_record_experience_entry` is not edited | `_helpers.py:4895-4898`; `_record_experience_entry` (`:4805-4852`) also serves kill/recycle and its payload feeds skill compile; the hosted API never executes (ADR 0015) | Enqueue inside `_record_experience_entry` (fires on kill too); run inline in the API | VD |
| C3 | "What was merged" = the request's PR links, each read from GitHub read-only through the App: `merged`, `merge_commit_sha`, and the PR's changed files. An unmerged PR is skipped and named in the job output | `_helpers.request_pr_links` (`_helpers.py:4385`); `github_api.get_pull_request` (`agent_core/integrations/github_api.py:55`) and the `/files` read in `fetch_pr_diff_via_api` (`:66`); precedents ADR 0173 (Check deployment), ADR 0230 (PR review); ADR 0153 (read only) | Store merge state at close (a migration; nothing merges in our app); diff the default branch since the last read (updates what the request did not change) | VD |
| C4 | No merged PR → the repo-docs half writes nothing and the job says "nothing merged for this request yet — Re-run understanding after merging". The brain half still runs | The brain half reads the signed record, not code (ADR 0154 §2) | Wait or poll for the merge (no poller; never on a push, ADR 0141 §3) | VD |
| C5 | Repo-docs half = the Re-run click's re-read, per repo with a merged PR: `cmd_onboard_repo(trigger="reread", reindex=True, rewrite_stale_repo_docs=True)`, plus the folder page of each added file. Only pages linking to a changed or deleted file, those folder pages, and the Overview are rewritten | `agent_core/cli/onboard.py:984-1001`; link check marks exactly those pages stale (`agent_core/repo_docs.py:114-144`); scoped write (`repo_docs.py:718-735`, `agent_monitoring/db_sqlite.py:3794-3859`) | A second rewrite path (N10); rewrite every page | VD |
| C6 | Repo ADRs are rendered by code, no model, from the signed `feature_spec`'s `decisions_verified` and `alternatives_considered`: one page `decisions/request-<first 8 of dossier id>` per repo with a merged PR. Each entry links to the request and carries a **Changes:** line of the pages this close rewrote. It passes `assert_storable`, is listed on the `decisions` index, and is carried unchanged through a full rewrite | ADR 0231 §4 and its amendment (Decisions page, Changes line); `agent_monitoring/packet_types.py:86-107`; `repo_docs.py:56`; a full write deletes unlisted pages (`db_sqlite.py:3859`) | AI-written repo ADRs (ADR 0231 §4 forbids reconstruction); keep them in `wiki_pages` (the unscoped wiki GET returns every page, `api/_wiki.py:42-62`) | VD |
| C7 | Brain half = one class-D pass on the existing key `baseline_deriver`, proposing anchored change lists (ADR 0170) for 01, 03, 12, 02, 04, 06, 08 from the request's signed record. An op whose evidence is not a verbatim line of that record is dropped. No op → no card | ADR 0154 §2, ADR 0235 §4; ADR 0116 class D "document drafting for human ratification"; `agent_core/baseline_ops.py:150` | Proposals into 05/07/09/10/11 (each has its own source); a new model key (a K6 ask for nothing) | VD |
| C8 | 02/04/06/08 get `ProseShape` entries in `SECTION_SHAPES` with fixed headings — 02: Technical Constraints, Organizational Constraints, Conventions · 04: Technology Decisions, Top-level Decomposition, Approaches to Quality Goals, Organizational Decisions · 06: Runtime Scenarios · 08: Domain Concepts, Design Patterns, Operational Concepts. §06 links to repo-docs workflow pages and never restates them | `ProseShape` is section-agnostic (`baseline_ops.py:290-300`); `SECTION_SHAPES` `:364-370`; ADR 0231 amendment "One home" (§06 row) | A new shape class | VD |
| C9 | A close proposal waits on its sign-off card. Approve writes the text as the next version and ratifies it. Reject writes nothing | #44 | Write it now as an unsigned version — a rejected text stays live, and 02/04/06/08 never get replaced | ADR 0237 §1 |
| C10 | Approve runs existing code in this order: (1) refuse if the section's version (0 when no row) is not the one proposed against; (2) point the card at the next version (`update_approval_patch_data`); (3) `upsert_baseline_section` with the proposed text; (4) `recompute_section_staleness`, which finds this card open and opens no duplicate; (5) `_approve_section_ratification`. Reject resolves the card only, with no note withdrawal | `_helpers.py:4960-4995`; ADR 0168 withdraw skips a card at `target_version >= new` (`db_sqlite.py:2991`, `:3009-3041`); `staleness.py:79-111`; `db_sqlite.py:956`; reject branch `_helpers.py:6647-6680` | A second writer of `ratified` (ADR 0047 §5) | VD |
| C11 | The pass opens one card per proposed section for its accountable persona (the org slot, else the earliest admin as substitute). The card carries `close_proposal.dossier_id`; a section that already has a card with that id is skipped, so a second run or a second close adds nothing | `SECTION_ACCOUNTABLE_PERSONA` (`_helpers.py:2466`); `_resolve_org_persona_assignee` (`:4599`); `close_dossier` has no double-close guard (`db_sqlite.py:2069-2075`) | A migration for a close-run ledger | VD |
| C12 | The claim check runs on proposed 01/03/12 text before the card opens, and the marks show on the card. On approve they are stored as the new version's claim-check row, so the fresh signature is not returned | ADR 0235 Consequences; `agent_core/brain_claims.py:33`, `:369` | Check only on the next understanding run — the signer would sign without the flags (ADR 0234) | VD |
| C13 | §09 lists both kinds of record: the mirror's, by U41's one rule `repo_docs._decision_records`, and our repo-ADR pages. It is drafted by code (title, status, date, one-line decision, link) at the same moments as 01/03/12/11. No record → no row. The mirror is not widened to a top-level `adr/` | #45; `repo_docs.py:188-199`; ADR 0135 trigger; widening changes the 01/03/12 corpus and re-stales signatures (ADR 0154 Consequences: "not a default") | Customer records only; widen the mirror | ADR 0237 §2 |
| C14 | A §09 contradiction is found by the brain-claim `where` check on each entry's one-line decision, shown on the §09 card as "the code docs say otherwise"; no keep/remove on §09 | #46; ADR 0236 §2 | No contradiction check in this unit | ADR 0237 §3 |
| C15 | Every failure is loud and leaves the close alone. The job exits 1 with the reason; a repo's rewrite is one write or none; a failed section opens no card while the others proceed; nothing is half-written | ADR 0039, ADR 0122/0132; `db_sqlite.py:3794` (one transaction) | Retry silently; mark the close failed | VD |
| C16 | No migration | Proposals ride on the card's `patch_data`; §09 marks use `section_claim_checks`; repo ADRs are `repo_docs_pages` rows | A proposals table | VD |
| C17 | One test: `tests/test_close_update_leaves_other_closes_alone.py` | #47 (K7) | No test | VD |
| C18 | The demo shows a shipped close and a killed close on personalAgent | #48 | Shipped only | VD |

### Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/86 `tasks/01` | §09 from real records | 1 | A product whose mirror holds decision records gets an `observed` §09 row listing exactly those records (title, status, date, link); a product with none gets no §09 row; a second run with unchanged records writes nothing | `tasks/01` criteria (row count and version before/after) |
| phase-b/86 `tasks/02` | §09 contradictions surfaced | 2 | A §09 entry contradicted by cited repo-docs lines is marked "the code docs say otherwise" on the §09 card; the record text is byte-identical; no keep/remove control appears | `tasks/02` criteria |
| phase-b/86 `tasks/03` | "when a feature closes" | 3 | Approving the closing go/no-go enqueues exactly one `close-update` job; kill, hand-close and recycle enqueue none; the close returns as today even when the enqueue fails | `tasks/03` criteria (jobs row counts per ending) |
| | "only what it changed" (repo docs) | 4 | After a shipped close with a merged PR, only the pages linking to the PR's changed files, the folder pages of its added files and the Overview have a new version; every other page's `content_hash` and `version` are identical | `tasks/03` criteria (per-page hash/version before/after) |
| | | 5 | A request with no merged PR changes no repo-docs page and the job prints the "nothing merged" line | `tasks/03` criteria |
| phase-b/86 `tasks/04` | repo ADRs | 6 | A `decisions/request-<id8>` page exists per merged repo, one entry per `decisions_verified` row, each linking to the request with a checked Changes line; it survives a full first-read rewrite unchanged | `tasks/04` criteria |
| phase-b/86 `tasks/05` | "only what it changed" (brain) | 7 | A shipped request whose signed record states a change opens one card per changed section to that section's accountable person; one stating none opens no card; no section row changes at close | `tasks/05` criteria (approvals and `baseline_sections` before/after) |
| | | 8 | Running the job twice on the same close opens no second card and rewrites no page | `tasks/05` criteria |
| phase-b/86 `tasks/06` | the signer decides | 9 | The card shows before → after, the signed-record lines, and (01/03/12) claim marks; Approve writes one new version and ratifies it; Reject leaves the section, its version and signatures identical | `tasks/06` criteria |
| phase-b/86 `tasks/07` | other workflows untouched | 10 | Kill, hand-close and recycle leave sections, sign-off cards and repo-docs pages byte-identical; a no-change shipped close writes nothing | `uv run pytest tests/test_close_update_leaves_other_closes_alone.py -q` → `1 passed` |
| demo | the scenario | 11 | On app.vyomgrid.com after a deploy the owner asks for: the owner closes one personalAgent request whose PR is merged; Repo docs shows new versions only on the pages linking to the changed files and a Decisions page for that request; the Inbox shows one sign-off card per changed brain section with before → after. An admin then closes a second request without shipping and nothing changes | owner demo (Walk: admin, one closed request) |

### Out of scope

- Widening the doc mirror to a top-level `adr/` folder — a customer with ADRs only there gets no §09 until a later unit decides it (C13).
- Pushes outside a request (A7) — out of scope for request 05 (#20–#21).
- Close proposals into §05, §07, §09, §10, §11 — each has its own source (C7).
- A Postgres run of the changed store paths — the owner's own harness (as U41 VD21).
- Which later steps read the repo ADRs — Section B (ADR 0231 §5).

## U48 — understanding reads every ticked folder

**Date:** 2026-10-02 · **Statements covered:** #70–#88 · **Spec:**
[phase-b/91](../../specs/phase-b/91-understanding-reads-every-ticked-folder/spec-plan.md) ·
**ADR:** [0244](../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md)
(ADRs 0231–0237 are not re-decided; 0159 §3 is superseded)

### Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | A route's handler file comes from the function with an edge into the Route when the node has none | F3: every route link stored `unverified` (`codebase_map_project.py:296-307`) | — (bug fix, #71) | VD1 |
| C2 | A route claim is backed only by a verified route link, the named repo first | F3c: a caller's entry-points line backed it (`brain_claims.py:235`) | Keep the fallback | VD2 |
| C3 | A docs-only folder is read, described and its `.md` files linked | #73; F2 | Leave docs to the brain only | ADR 0244 §2 |
| C4 | A ticked folder is read in full at every depth after a one-call skip check; default read; skips shown; marks stable | #75–#77; F8 | Raise the caps; read everything with no skip check | ADR 0244 §1 |
| C5 | A nested label folds into its outer part | D4 (#75) | Precedence to the inner label | ADR 0244 §4 |
| C6 | Routes become seams with an `unknown` consumer row; never guessed | #74; F6 | Guess consumers from the other repo's docs | ADR 0244 §3 |
| C7 | An admin confirms a caller with a dropdown on Product → Connections (`declared`) | #83 | No control | ADR 0244 §3 |
| C8 | An unlinked name is searched for in code (markdown never counts) | #79; F3 config values | Mark not checked; keep not found | ADR 0244 §6 |
| C9 | Two buttons: Re-run understanding keeps everything; Start fresh rebuilds the roster and repo docs, never sections, signatures or close pages | #84–#85 | Auto-delete a folded part | ADR 0244 §5 |
| C10 | Role "other" stays kind `service` | #82 | New kind; `library` | VD11 |
| C11 | Skip check shares `repo_docs`; `repo_docs` + `brain_claims` to high effort / 32000 | #86–#88 (K6) | A new key; stay on low effort | ADR 0244 §7 |
| C12 | No migration, no new test, no new route | state rides on `onboarding_state` JSON and link rows | A skip-marks table | VD14 |

### Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/91 `tasks/01` | routes are linked | A1 | personalAgent's map has ≥ 4 endpoints each with a backend handler file | `tasks/01` criterion 1 |
| | no false route credit | A2 | a route claim is found only through a route link, naming the repo | `tasks/01` criteria 2–3 |
| | | A3 | `repo_docs`/`brain_claims` on high effort, 32000 | `tasks/01` criterion 4 |
| phase-b/91 `tasks/02` | "anything the code doesn't back is flagged" — and only that | A4 | `personal-agent-vyomgrid` found by code text; `GoogleWorkspaceProvider`, `canonical_key`, `whatsapp-cloud-api` stay not found | `tasks/02` criterion 1 |
| phase-b/91 `tasks/03` | the docs folder described | A5 | `folders/docs` has a summary and ≥ 5 `.md` links; the docs part's purpose is real | `tasks/03` criteria 1–2 |
| phase-b/91 `tasks/04` | every ticked file read or shown skipped | A6 | `missing: 0`; no call over 60,000 chars; no file cut | `tasks/04` criteria 1–2 |
| | | A7 | a broken skip check skips nothing; a re-run keeps every mark | `tasks/04` criteria 3–4 |
| phase-b/91 `tasks/05` | one android part | A8 | no `android/app` block on a fresh roster; an existing one is left | `tasks/05` criteria 1–2 |
| | connections recorded | A9 | seams for POST /v1/ask, GET+POST /v1/events, each with one `unknown` row; a re-run adds nothing | `tasks/05` criteria 3–4 |
| phase-b/91 `tasks/06` | the owner acts | A10 | fold hint; Add caller replaces `unknown` with `declared` | `tasks/06` criteria 1–2 |
| | | A11 | Start fresh asks first, then rebuilds; sections, approvals, claim checks and close pages byte-identical | `tasks/06` criteria 3–5 |
| demo | the scenario | A12 | On app.vyomgrid.com after a deploy the owner asks for: Re-run understanding on personalAgent → full docs pages, seams with "unknown consumers — human check", §03 without the false flags but still flagging `GoogleWorkspaceProvider`; a second Re-run opens no card | `tasks/07` criterion 3 (owner demo) |

### Out of scope

- Inferring consumers from any repo.
- Deleting a repo connection's blocks and seams (an existing gap; Start fresh clears them).
- A hosted cbm upgrade — `tasks/01` records the evidence (VD13) only.
- A Postgres run of the store changes — the owner's own harness.
