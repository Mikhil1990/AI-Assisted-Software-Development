# Spec Plan: the brain checked against the code — every code claim in 01/03/12 marked before anyone signs

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U42** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0234](../../../../decisions/0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md) (flags before sign-off, never blocking; signed sections re-checked; the audit stays a manual report) ·
[0236](../../../../decisions/0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) (amends 0234: the acceptance case, how each claim is checked, what starts the re-check, what keep/remove does).
Reads what [0233](../../../../decisions/0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md) / U41 built (the repo docs and their verified links).
**Status:** `built` · 2026-09-30 · unit U42 · sessions A, B and C built, uncommitted, not deployed · one new test (`tests/test_brain_claims_leave_sections_alone.py`); full `uv run pytest` 671 passed / 10 failed / 13 skipped (7 of the 10 fail identically at `HEAD`; 3 sandboxed-onboarding failures unexplained, see the log) · **fixed 2026-09-30:** a signature made after its flags no longer returns (VD9 note), setup checks the draft that run just made (VD6 note), keep/remove always leaves an open card (VD12 note); full pytest not re-run by owner instruction · Postgres run of `0069`, the live prod §12 text and a multi-repo product not verified · `has_stale_ratification` on the Product list is unchanged by design (owner, 2026-09-30)
**Request:** [05-product-brain-and-repo-docs-from-code](../../../requests/05-product-brain-and-repo-docs-from-code/request.md)

Moves the scenario's second sentence: *"When the brain is drafted, anything the code doesn't back is
flagged before I sign."* It also moves the Walk's "the EventSink §12 re-check".

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` → `tasks/02` | **`0069_section_claim_checks`** (in `tasks/01`) | the marks table on both backends; the check step (extraction, code checks, the cited AI check) wired at the end of setup and of Re-run understanding, failing loudly; personalAgent's §12 marked as VD1 says |
| B | `tasks/03` → `tasks/04` | none | a signature made before its version's flagging check returns as needs re-signing; the one approved test; the marks on the sign-off card |
| C | `tasks/05` | none | keep-as-a-plan / remove on the card and its route; the help FAQ; `map/` rows; the ADR-0171 docstring |

Order is strict: A → B → C (B reads A's rows; C writes through B's panel). Each task file's
Evaluation Criteria are verified in full before the next task in the group starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. The owner runs the full suite once at the end
of a session, not as a baseline before it (owner preference). A session records the count it finds
and says so if it differs. **One new test is owner-approved** (statement #36, K7):
`tests/test_brain_claims_leave_sections_alone.py`, in `tasks/03`. No other test is added.

**Deploy:** pushing to `main` deploys app.vyomgrid.com; never without the owner asking (K8). The
request's demo (Shown on app.vyomgrid.com, personalAgent, Walk: admin, the EventSink §12 re-check)
is after session C.

---

## Problem

personalAgent's §12 glossary was drafted from the product brief and signed. It says EventSink is the
single interface where "pause, exclusions and persistence live in one place". The code at `5b9fd8a`
has `EventSink` and both collectors emit into it, but pause is checked in each collector and
exclusions are applied by the notification mapper (evidence § U42 sweep).

Nothing flagged the claim before signing. The audit's extractor (ADR 0171) would still not flag it:
it only emits claims with a literal target, so it marks `EventSink` found and drops the false half.

U41 now keeps per-repo docs whose lines are linked to files and checked by code. This spec marks each
code claim in 01/03/12 against those lines and shows the marks on the sign-off card. It returns
signatures made without seeing the marks, and lets the signer keep a flagged claim as a plan or
remove it.

## Decisions Required Before Implementation

All closed 2026-09-30. Each row names where it landed.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Which claim is the acceptance case~~ | ~~owner #30 → ADR 0236 §1, VD1~~ |
| ~~2~~ | ~~Claim grain: which kinds are extracted, how each is checked, what an uncheckable claim shows~~ | ~~owner #31 → ADR 0236 §2, VD2–VD4~~ |
| ~~3~~ | ~~Where the per-claim marks live~~ | ~~owner #32 → VD5, VD11~~ |
| ~~4~~ | ~~First-read ordering (drafts precede that repo's docs)~~ | ~~owner #33 → VD6, VD7~~ |
| ~~5~~ | ~~The one-time re-check's trigger, idempotence, and the all-found case~~ | ~~owner #34 → ADR 0236 §3, VD9~~ |
| ~~6~~ | ~~Workload class, budget, truncation~~ | ~~owner #36 (K6) + ADR 0116/0156, ADR 0122/0132 → VD7, VD8~~ |
| ~~7~~ | ~~Card behaviour; what keep/remove does; dossier and request pages unchanged~~ | ~~ADR 0234 §2, ADR 0039, owner #35, #36 (K3) → ADR 0236 §4, VD10–VD12~~ |
| ~~8~~ | ~~Housekeeping: ADR 0171 §9, the `cli/audit.py` docstring~~ | ~~ADR 0234 + 0236 (dated notes on 0171/0234/0048/0170) → VD13~~ |
| ~~9~~ | ~~Tests~~ | ~~owner #36 (K7) → VD15~~ |

## Verified Decisions

- **VD1 — the acceptance case** (ADR 0236 §1, owner #30). On personalAgent `5b9fd8a`, §12's EventSink
  row yields at least two claims:
  - a `name` claim for `EventSink` → **found**, linked to `android/app/src/main/java/com/personalagent/collect/EventSink.kt`;
  - a `where` claim covering "pause and exclusions live in one place" → **from your docs, not found in
    code**, citing at least one of `entry-points:13` (SmsReceiver … "unless collection is paused or the
    sender is excluded"), `folders/android/app:15` (NotificationCollector … "when collection is not
    paused"), `folders/android/app:14` / `:32` (exclusions "enforced by the notification mapper").

  The unit catalog's U42 done-condition reads: *personalAgent's signed §12 returns as "needs
  re-signing" with "pause and exclusions live in one place" flagged "from your docs, not found in
  code", while "EventSink" itself is marked found in code with its link.*
- **VD2 — claim kinds** (ADR 0236 §2, owner #31). The extraction call returns, per section, claims of
  three kinds:
  - `name` — a class, interface, function, command or env-var identifier;
  - `route` — an HTTP path, optionally with its method;
  - `where` — a statement of where or how behaviour lives or flows ("in one place", "all X go through
    Y", "only Y does Z", "X is persisted by Y").

  A claim about a database table is returned as kind `table` and always marked **not checked** ("repo
  docs don't link tables" — U41 VD2).

  Not extracted: statements that are not about the code (goals, personas, who approves), and lines
  already worded as plans (starting `Planned:` or in future tense).

  Each claim carries `unit_key` (the §12 term, or the 01/03 `##` heading it sits under) and `quote`.
  Code checks that `quote` appears verbatim in that unit's body. A claim that fails this check is
  dropped and counted in the limits line (`limits_json.dropped`), never silently.
- **VD3 — the code checks** (ADR 0236 §2). They read `repo_docs_pages` / `repo_docs_links` of every
  connection of the product (`list_repo_docs_pages`, `get_repo_docs_page`, `list_repo_docs_links`,
  `db_sqlite.py:3877-3915`). Only links with `status = 'verified'` count; a `stale` or `unverified`
  link never makes a claim found.
  - `name` → **found** iff a verified link has `target_name` equal to the name (a `Class.method` name
    is also matched by its method part, as U41's check does), or a verified `file` link whose file stem
    equals the name. Otherwise **not found**.
  - `route` → **found** iff a verified `route` link matches, or an `entry-points` line names the path
    and carries a verified `file` link. Paths are compared through `agent_core/audit.py::_route_key`
    (imported, not changed). Otherwise **not found**.
  - An env var is a `name` claim, checked by the same rule.
  - A connection whose repo docs are absent, or whose `repo_docs` step is `error`, makes every claim
    **not checked** with the reason `repo docs not written for <repo>`. It never makes a claim found.
  - **Amended 2026-09-30 (owner #38, session B).** A `name` claim with no verified link whose name still
    appears as a whole word in a repo-docs line is **not checked** ("named in your repo docs, not linked
    to code"), not **not found**. A name with no mention at all, or one whose only links are `stale`,
    stays **not found**. Reason: `Exclusions` is in personalAgent's docs but linked to another file.
  - **Amended 2026-10-02 (owner #79, #71; [ADR 0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §6, spec [phase-b/91](../91-understanding-reads-every-ticked-folder/spec-plan.md) VD2, VD8).** `route` → found only through a verified `route` link (the entry-points-line fallback is removed); a connection the claim names is tried first. A `name` claim still `not_found` after the link rules is searched for as a whole word in the repo's code (per-run clone, markdown never counts); a hit → **found** "text match in <repo>/<path>:<line>", no hit → stays **not found**, a failed clone → **not checked**.
  - **Superseded 2026-10-02 for names absent from code (owner #102; spec [phase-b/91](../91-understanding-reads-every-ticked-folder/spec-plan.md) VD8 amendment).** The 2026-09-30 "named in your repo docs = not checked" ruling no longer stands for a name that appears in no code file: the code search also covers it, so a plan-only name is **not found** again; a name found in code is **found**.
- **VD4 — where-claims: the AI cites, code decides** (ADR 0236 §2).
  - **Candidates.** For each `where` claim, code picks candidate lines: every repo-docs line that shares
    at least one content word with the claim. Words are case-folded, at least 4 letters, and CamelCase
    is split (`EventSink` → `event`, `sink`). At most 40 lines per claim and 200 per call, ranked by
    the number of shared words. Each line is given as `page_key:line_no` plus its text.
  - **The call.** One call per section returns, per claim,
    `{"claim_id", "verdict": "backed"|"contradicted"|"silent", "cites": ["page_key:line_no", …]}`.
  - **The mark (code only).**
    - `backed` with at least one cited line that exists in the stored pages and has a verified link →
      **found**, showing those links.
    - `contradicted` with the same → **not found**, showing the cited lines as "what the code docs say".
    - Anything else (`silent`, no valid citation, an unknown `claim_id`) → **not checked** with the
      reason.
  - The model never sees marks and never writes one.
- **VD5 — storage: one migration, one table** (owner #32). Migration **`0069_section_claim_checks`**
  (`down_revision = "0068_repo_docs"`), both backends.
  - `section_claim_checks` columns: `id`, `tenant_id`, `product_id`, `baseline_section_id`,
    `arc42_section`, `section_version`, `docs_fingerprint`, `claims_json`, `limits_json`, `status`
    (`done｜error`), `error` (nullable), `checked_at`.
  - `docs_fingerprint` is the sha256 of the sorted
    `(repo_connection_id, page_key, content_hash, status)` tuples of every repo-docs page of the
    product's connections.
  - Unique `(baseline_section_id, section_version, docs_fingerprint)`; index
    `(tenant_id, baseline_section_id)`.
  - `claims_json` is a list of `{claim_id, kind, unit_key, quote, mark (found｜not_found｜not_checked),
    links[], cited_lines[], reason, action (null｜kept_as_plan｜removed), acted_by, acted_at}`.
    `claim_id` = the first 12 hex characters of the sha256 of `arc42_section`, `unit_key`, `kind` and
    `quote` joined by NUL — derived, never model-supplied, as `agent_core/audit.py::promise_id` does.
  - `limits_json` = `{dropped, not_checked, repos_without_docs[]}`.
  - Store functions, added to `db.py`, `db_sqlite.py` **and** `db_postgres.py` together (A7):
    - `insert_section_claim_check(conn, org_id, row)`
    - `get_latest_section_claim_check(conn, org_id, baseline_section_id, section_version)` — newest
      `checked_at`, any fingerprint
    - `get_section_claim_check(conn, org_id, baseline_section_id, section_version, docs_fingerprint)`
    - `set_section_claim_actions(conn, org_id, check_id, claims_json)`

    Every statement filters on `tenant_id = org_id`.
  - No delete cascade: `baseline_sections` rows are never deleted (no `DELETE FROM baseline_sections`
    in either backend). The check never writes `baseline_sections`.
- **VD6 — the step, and when it runs** (owner #33). New module `agent_core/brain_claims.py`,
  `check_brain_claims(conn, org_id, product_id) -> dict` (per-section outcome).
  - For each of 01, 03 and 12 at its current version:
    - if a row exists for `(section, version, fingerprint)`, skip it with no call;
    - if a row exists for `(section, version)` under another fingerprint, reuse that row's claims (no
      extraction call) and re-run only VD3/VD4;
    - otherwise extract, then check.
  - It runs in exactly two places:
    - **(a) at the end of setup.** A new optional `_finish` callback `check_brain_claims(notify)`,
      placed after the `write_repo_docs` block (`agent_core/agents/onboarding.py:534-544`) in the same
      try/except shape. It is wired in `cmd_onboard_repo` only when `org_id` and `connection_id` are set
      and the trigger is `first_read` or `new_repo` (the moments that draft). The step name is
      `brain_claims`.
    - **(b) at the end of Re-run understanding.** In `cmd_understand_product`
      (`agent_core/cli/onboard.py:999-1020`), after `run_understanding` returns.
  - It never runs on `reread` or `webhook`. `run_understanding`, `derive_product_sections_from_inputs`
    and `_reread_stale_repos` are not changed.
  - *Note 2026-09-30 (fix, owner #33 honoured):* (a) as built ran inside `_finish`, **before**
    `cmd_onboard_repo` redrafted the brain, so a first setup checked nothing and a new repo checked
    the previous version. (a) now runs in `cmd_onboard_repo` right after `run_understanding` succeeds
    for `cross_repo`/`new_repo` (the per-repo `"repo"` pass drafts nothing), recorded as the
    `brain_claims` step through `on_progress`; the `_finish` callback is removed. Same exit-1 shape.
- **VD7 — failure is loud and never reads as "all found"** (ADR 0122, ADR 0132). The failures are
  `LLMEmptyContentError`, missing credentials, a reply that is not the stated JSON, and a store error.
  - In (a): no row for that section (earlier rows stay), step `brain_claims` = `error` with the reason,
    and `cmd_onboard_repo` exits 1 after printing its result, the same shape as `repo_docs`.
  - In (b): the command prints that understanding succeeded, then `error: brain claims not checked:
    <section>: <reason>`, and exits 1.
  - Neither path writes a row with an empty or partial `claims_json`.
  - The card shows "Claims not checked yet" when no row exists for the version.
- **VD8 — model and limits** (owner #36, K6). New agent key **`brain_claims`** in class B:
  `accounts/fireworks/models/glm-5p3-flash`, `reasoning_effort` `low`, `max_tokens` 8000 — the same
  row as `audit_promises` and `repo_docs`.
  - It is written into `config/local.json` and `config/config.example.json` together, and added to both
    files' class-B comment line.
  - Calls per run: at most one extraction call per section, only for a version with no claims yet (≤ 3),
    and at most one check call per section that has `where` claims (≤ 3).
  - New prompt pack `agent_core/prompts/brain_claims/`: `system.md` (carrying
    `<!-- prompt_version: 1 -->`), `extract.md`, `check.md`. `agent_core/prompts/audit_promises/` is
    not touched (K9).
- **VD9 — returning signatures** (ADR 0236 §3, owner #34). This runs right after a row with at least
  one `not_found` claim is written.
  - It looks at every approved, non-stale `section_ratification` of that section
    (`list_resolved_section_ratifications`) that meets all three conditions:
    - its snapshot version equals `section_version` (read the same way `staleness._snapshot_version`
      does);
    - its `resolved_at` is earlier than the row's `checked_at`;
    - `find_open_section_ratification(section, persona, section_version)` is None.
  - For each such signature, in this order:
    1. `db.mark_ratification_stale(conn, id, against_version=section_version)`;
    2. `db.create_section_ratification_approval(…, target_version=section_version, persona=,
       assigned_to=, supersedes=id, extra_patch_data=…)`, where `extra_patch_data` merges
       `staleness._substitute_flag(appr)` and `staleness.reliability_digest_patch_data(conn, org_id,
       arc42_section)`. Both are imported from `staleness.py`, which is not edited.
  - A row whose claims are all `found` or `not_checked` touches no approval.
  - `recompute_section_staleness` is neither edited nor called here.
  - Signatures on older versions stay the stale path's business.
  - Running twice changes nothing: the stale flag is monotonic, and the open-gate lookup stops a
    duplicate.
  - *Note 2026-09-30 (ADR 0236 §3, "a signature made after the signer saw the flags is never returned
    for them"):* a flag is a `not_found` claim with no `action`. A signature returns only when the new
    row flags a claim that was **not** `not_found` in the latest row for (section, version) checked
    before the signature's `resolved_at` (`get_latest_section_claim_check(…, before=)`, an optional
    argument on both backends); with no such row every flag counts (the one-time re-check). A claim's
    `action`/`acted_by`/`acted_at` now survive a re-check (reuse path and `_mark`), so a claim kept as
    a plan stays kept and never returns a signature.
- **VD10 — the sign-off card** (ADR 0234 §2, ADR 0039). Only `Approvals.tsx`'s `isSectionRatification`
  branch changes. A "Checked against the code" panel renders **above** the section text block
  (`Approvals.tsx:914`), from the `claim_checks` field (VD11):
  - Flagged claims come first: the quote, the words "from your docs, not found in code", and the cited
    lines with their source links (the same chip rendering U41's `RepoDocs.tsx` uses).
  - Then a collapsed line "N found · M not checked" that opens to the list (found claims with their
    link, not-checked claims with their reason), and the limits line.
  - With no row it reads "Claims not checked yet"; with an error it reads "Couldn't check: <reason>".
  - Per flagged claim there is a three-way choice, *Leave* (default) / *Keep as a plan* / *Remove*, and
    one **Apply changes** button (`tasks/05`). These controls are hidden when the gate is resolved or
    `ratificationVersionMismatch` is true.
  - Approve and reject are never disabled by flags.
  - `SectionDelta`, the §11 attached-digest `Reveal`, `Dossier.tsx` and the request page are not changed.
- **VD11 — how the card gets the marks** (owner #32, #36 K3).
  `GET /api/products/{product_id}/baseline/{arc42_section}` (`agent_monitoring/api/_app.py:2887-2902`)
  adds one field, `claim_checks`: `get_latest_section_claim_check` for the row's current `version`,
  with `claims_json`/`limits_json` parsed, or `null`.
  - The list route `GET /api/products/{product_id}/baseline` (`:2866`) is not changed.
  - The Product sections page (`pages/product/sections.tsx:87`) reads the same route and ignores the
    field.
- **VD12 — keep as a plan / remove** (ADR 0236 §4, owner #35, #36 K3). New route:
  `POST /api/products/{product_id}/baseline/{arc42_section}/claim-actions`, CSRF-checked like the other
  cookie-decider routes, body `{"version": int, "actions": [{"claim_id", "action": "keep_as_plan"|"remove"}]}`.
  - **Refusals.** `404` for another org's product. `409` when `version` is not the section's current
    version. `403` unless the caller passes `_require_section_ratification_approver`
    (`agent_monitoring/api/_helpers.py:4905`) for the open gate at `version`. `422` for an unknown
    `claim_id` or one whose mark is not `not_found`.
  - **Effects, all in one transaction:**
    1. **Build the ops.**
       - §12: `keep_as_plan` → `amend` the term's definition to `Planned: <definition>`; `remove` →
         `drop` the term with evidence `removed at sign-off by <user>: not found in code`.
       - 01/03: `amend` the unit's body with `quote` replaced by `Planned: <quote>` (keep) or deleted
         (remove).
    2. **Apply.** `agent_core/baseline_ops.py::apply_ops` with `SECTION_SHAPES[arc42_section]` and a
       `doc` built from the section's own current text, so the verbatim-identifier rule holds. Any
       rejected op → `422` naming the reasons, nothing written.
    3. **Store.** `upsert_baseline_section` with the stored `input_digest` and
       `produced_by="claim_action"`. The version goes up by exactly 1, and ADR 0168's
       `_withdraw_stale_section_ratifications` withdraws the open card in the same write.
    4. **Stale older signatures.** `recompute_section_staleness`, called unchanged, as drafting calls it.
    5. **Open the new card.** If `find_open_section_ratification` for the same persona at the new
       version is None, `create_section_ratification_approval` for that persona and `assigned_to`,
       `supersedes` = the withdrawn gate, with the same `extra_patch_data` rule as
       `api_open_section_ratification`.
    6. **Copy the marks.** `insert_section_claim_check` for the new version with the same
       `docs_fingerprint`: removed claims are gone, and kept claims carry `action = kept_as_plan` and
       their quote as rewritten. No model call.
  - Returns the section as VD11 shapes it.
  - *Note 2026-09-30:* "one transaction" is not what the store gives — every store call commits on its
    own. The route now guarantees the outcome instead: right after the version-bumping upsert it opens
    the new card (step 5 moved up), then restores the digest, runs step 4 and step 6. If any of those
    fails it re-opens the card if missing and returns `500` saying the section moved and its card is
    open; the marks copy may be missing ("Claims not checked yet"), a card never is. A permanent
    failure of the card write itself would need a real transaction (a store change, K1) — not done.
    The open card is now found by (section, version) for any persona the caller may resolve (a
    returned card keeps its original signer's persona), and the new card copies that persona.
- **VD13 — housekeeping** (ADR 0234, ADR 0236).
  - The `cmd_audit` docstring (`agent_core/cli/audit.py:196-199`) keeps "no trigger, no schedule" for
    the manual Run audit and adds "its checker's method is reused on drafted brain sections by
    `agent_core/brain_claims.py` (ADR 0234, ADR 0236)".
  - Dated notes were added on 2026-09-30 to the Status lines of ADRs 0234, 0171, 0048 and 0170. The
    notes say "narrowed" / "extended", never "superseded", because `cli/audit.py::_select_documents`
    drops any ADR whose Status line contains "supersed".
- **VD14 — help** (ADR 0232 §4's customer-wording rule applied here). `docs/help/roles-and-reviews.md`
  gains one FAQ after "What does 'Out of date' or 'Needs re-signing' mean?" (`:256`):
  **"Why are some lines flagged on a sign-off card?"**. It explains the three marks, that a flagged
  line can be kept as a plan or removed before signing, that signing is never blocked, and that a
  section signed before its lines were checked can come back as Needs re-signing once.
  Re-render with `scripts/render_help_docs.py --write`.
- **VD15 — the one test** (owner #36, K7). `tests/test_brain_claims_leave_sections_alone.py`, in
  `tasks/03`, with the model stubbed. On a seeded product whose 01/03/12 claims are all found, after
  `check_brain_claims`:
  - each `baseline_sections` row's `text`, `content_hash`, `version` and `input_digest` are identical;
  - the `approvals` row count is unchanged;
  - no approval has `stale = 1`.

## Existing System Fit

**Reused, not rebuilt:**
- the audit's pattern of a model that extracts while code decides (ADR 0171), and its `_route_key`;
- U41's `_finish` callback shape and step notifications, and its store-function pattern;
- `load_config(agent=…)` + `LLMClient`, and `LLMEmptyContentError`;
- the stale-signature store calls (`mark_ratification_stale`, `find_open_section_ratification`,
  `create_section_ratification_approval`) and `staleness.py`'s two patch-data helpers;
- ADR 0168's pending-gate withdraw inside `upsert_baseline_section`;
- ADR 0170's `apply_ops` and `SECTION_SHAPES`;
- the section lookup route the card already calls;
- `_require_section_ratification_approver`.

**New:** one module (`agent_core/brain_claims.py` — no existing module checks drafted sections), one
prompt pack, one migration, one read field, one write route, one card panel.

## Blast radius

**CHANGE** rows name who else reads the thing and how each is kept unaffected. **LEAVE ALONE** rows
name the criterion that proves it.

| Surface | Path:line | Verdict | Why, and how neighbours stay unaffected |
|---|---|---|---|
| Migration | `agent_monitoring/migrations/versions/0069_section_claim_checks.py` (new) | CHANGE | VD5. One new table; no existing table altered. Seam reused: U41's `0068` pattern. |
| Store router + both backends | `agent_monitoring/db.py`, `db_sqlite.py`, `db_postgres.py` | CHANGE | Four new functions only (A7). No existing function's signature or query changes. |
| Brain-claims module | `agent_core/brain_claims.py` (new) | CHANGE | VD2–VD4, VD6, VD7, VD9. No existing caller. Reuses `audit._route_key`, `load_config`, the stale-signature store calls. |
| Prompt pack | `agent_core/prompts/brain_claims/` (new) | CHANGE | VD8. No other pack touched (K9); `audit_promises/` byte-identical. |
| `_finish` | `agent_core/agents/onboarding.py:467` (`_finish`), `:534` (after `write_repo_docs`) | CHANGE | New optional kwarg `check_brain_claims=None`. Every other caller of `run()` passes nothing and behaves as today. Seam reused: U41's `write_repo_docs` callback. |
| `cmd_onboard_repo` | `agent_core/cli/onboard.py` (callback wiring beside `repo_docs`, exit beside `repo_docs`'s) | CHANGE | Wired for hosted `first_read`/`new_repo` only; `reread`/`webhook` and the standalone CLI unchanged. |
| `cmd_understand_product` | `agent_core/cli/onboard.py:999-1020` | CHANGE | One step after `run_understanding`. The route `POST /api/products/{id}/understand` and its job args are unchanged. |
| Config | `config/local.json`, `config/config.example.json` (agents block beside `audit_promises` `:51`) | CHANGE | New `brain_claims` key only (VD8); no other key moves. |
| Section lookup route | `agent_monitoring/api/_app.py:2887-2902` | CHANGE | One added field (VD11). Its other reader, `pages/product/sections.tsx:87`, ignores it. |
| Claim-actions route | `agent_monitoring/api/_app.py` (new, beside `:2779`) | CHANGE | VD12. Reuses `apply_ops`, `upsert_baseline_section` + ADR 0168 withdraw, `recompute_section_staleness` as-is, `create_section_ratification_approval`, `_require_section_ratification_approver`. |
| Sign-off card | `agent_monitoring/frontend/src/pages/Approvals.tsx` (`isSectionRatification` branch, panel above `:914`), `api.ts` (`BaselineSectionDetail` `:735`, `applyClaimActions`) | CHANGE | VD10. Other card types' branches untouched. |
| Help | `docs/help/roles-and-reviews.md` after `:256` | CHANGE | VD14; re-render via `scripts/render_help_docs.py --write`. |
| `map/` | `map/01` feature row, `map/03` flow, `map/04` table, `map/05` route + field | CHANGE | §3.1: a surface and a contract changed. |
| Audit docstring | `agent_core/cli/audit.py:196-199` | CHANGE | VD13. Text only. |
| Drafting and its version rules | `agent_core/agents/product_import.py:959-1090` (`derive_product_sections_from_inputs`, `_derive_one`, digest skip `:1041-1049`) | LEAVE ALONE | `tasks/02` criterion 10 and `tasks/03` criterion 6: rows byte-identical; a digest-matched redraft still writes nothing. |
| Staleness | `agent_monitoring/staleness.py:66-118` (`recompute_section_staleness`) | LEAVE ALONE | `git diff --stat agent_monitoring/staleness.py` empty in every task. VD9 calls the store functions and imports two helpers. |
| Request page reader | `agent_monitoring/api/_helpers.py:2590-2612` (`_merge_baseline_fields`) | LEAVE ALONE | `tasks/03` criterion 5: its output for §12 is identical before and after a returned signature (it reads no stale flag). |
| Hand Re-sign / section list flag | `agent_monitoring/api/_app.py:2779-2845` (`api_open_section_ratification`), `:2857`, `:2880` (`has_stale_ratification`) | LEAVE ALONE | Code unchanged. `has_stale_ratification` does **not** turn true for a returned signature (it reads `ratified_against_version < version`, and the version does not move); the returned signature is the new pending sign-off card in the Inbox (owner, 2026-09-30, session C: the Inbox card is the signal; the Product label is unchanged). |
| Who-to-ask | `agent_monitoring/benchmark.py:94-104` (`_section_signer`) | LEAVE ALONE | `tasks/03` criterion 5: returns the same person (reads `resolved_by`, no stale filter). |
| Resolve guard | `agent_monitoring/api/_helpers.py:4905` (`_require_section_ratification_approver`); version-moved refusal (`db_sqlite.py:527-531`) | LEAVE ALONE | Reused by VD12 as-is. |
| Manual Run audit | `agent_core/cli/audit.py` (`cmd_audit`, `_load_promises`), `agent_core/audit.py`, `agent_core/agents/audit.py`, `audit_reports`, the `wiki_pages` promise cache | LEAVE ALONE | Only the docstring (VD13). `git diff --stat agent_core/audit.py agent_core/agents/audit.py agent_core/prompts/audit_promises` empty. |
| §11 attached digest | `Approvals.tsx:930-933`, `staleness.reliability_digest_patch_data` | LEAVE ALONE | Imported by VD9, not edited; the panel's JSX unchanged. |
| Dossier and request pages | `agent_monitoring/frontend/src/pages/Dossier.tsx`, the request page | LEAVE ALONE | `tasks/04` criteria 5–6: `git diff --stat` empty; the §12 artifact DOM unchanged. |
| Repo docs (U41) | `repo_docs_pages`, `repo_docs_links`, `agent_core/repo_docs.py`, `RepoDocs.tsx`, its two routes | LEAVE ALONE | Read only. |
| Understanding and re-read | `agent_core/cli/onboard.py:757` (`run_understanding`), `:961` (`_reread_stale_repos`) | LEAVE ALONE | Bodies unchanged; the step runs after them. |
| Change-list applier | `agent_core/baseline_ops.py` | LEAVE ALONE | Called by VD12, not edited. |
| Code-map projector, Level 1 | `agent_core/context/codebase_map_project.py`, `agent_monitoring/level_1.py` | LEAVE ALONE | Not read. |

## Boundaries and deferrals (recorded, not decided here)

- **U43 with D19:** the close-time pass that updates changed brain sections will produce new versions.
  VD6 checks them on the next understanding run. U43 decides whether its close pass also calls
  `check_brain_claims`.
- **Section B:** which later steps (brief, questions, design) read the marks, if any.
- **Sections 05/11:** not checked. §05 parts come from U41's folder pages; §11 is incident evidence.
- **Postgres run of `0069`:** checked with the owner's own harness, as U41 VD21.

## Review Notes — regressions that pass a naive reading of the criteria

1. **"Every claim is marked" passes with the false half never extracted.** A run whose §12 claims are
   only `name EventSink → found` meets "each claim has a mark". `tasks/02` criterion 2 requires the
   `where` claim and its `not_found` mark.
2. **A failed check that reads as all clear.** A caught exception that writes `claims_json = []`
   renders as "0 flagged". VD7: no row on failure, and the card says "Claims not checked yet".
3. **A stale link making a claim found.** A `name` check that ignores `status` passes on personalAgent
   while wrong elsewhere. `tasks/02` criterion 5 seeds one stale link.
4. **An invented citation.** A model that cites `contracts:999` must not produce a mark. VD4's
   existence check is `tasks/02` criterion 6.
5. **Re-staling a signature the signer made after seeing the flags.** Without VD9's
   `resolved_at < checked_at` rule, every Re-run would return the same section again. `tasks/03`
   criterion 4.
6. **One version per click.** Applying each choice separately bumps the version several times and
   opens several cards. VD12 is one POST, one version (`tasks/05` criterion 1).
7. **A duplicate card after keep/remove.** ADR 0168 already withdraws the open card inside the
   upsert, and `recompute_section_staleness` may open one for a stale persona. VD12's
   `find_open_section_ratification` guard gives exactly one open card (`tasks/05` criterion 1).
8. **Routes false-alarm.** U41 session A stored personalAgent's 4 `route` links `unverified`. A
   route-link-only check flags real routes, which is why VD3 falls back to entry-points lines. The
   no-false-alarm criterion (`tasks/02` criterion 3) is the check.
9. **A removed claim can come back.** A later 01/03 redraft replaces whole subsections, so when inputs
   change it can bring back the claim. It is then flagged again. Accepted (ADR 0236 Consequences),
   not a bug to suppress.
10. **Class B quality is unmeasured for citation judgement.** Class B runs at low effort. The
    personalAgent run in `tasks/02` is the evidence. Raising the effort is a K6 config ask, not a code
    change.
11. **A check failure hiding a good redraft.** At the end of Re-run understanding the command must
    print that understanding succeeded before it prints the check error (VD7). A test that only checks
    the exit code misses this.
12. **`test_hosted_connection_onboards_via_sandbox_and_persists_every_step_done` has a U41 cause
    (2026-09-30, from reading the code; not run by owner instruction).** Its `_FakeConn` has no
    `execute`, so U41's `repo_docs` step (84ca93e) errors on `first_read` and the command exits 1 where
    the test asserts 0. U42's second cause (the `brain_claims` step on the same fake connection) is gone
    since the VD6 note moved the check behind `run_understanding`. The U41 cause is owed by U41's
    owner; the sandboxed-materialize failures in all three tests are environmental (cbm daemon).

## Constitutional Alignment

One new module, one prompt pack, one migration, one read field, one write route and one card panel,
each justified above (A5, N11). No new service, datastore, queue or framework (N9). Store functions
are added to all three files (A7). Deterministic marks are kept separate from the model (A8,
ADR 0006). The model is reached through the `LLMClient` protocol with a config-only key (A6, N3, N4).
No seam is edited (K1): `db.py` gains functions, not a contract change. The one product-shape novelty,
a human edit of section text, is carried by ADR 0236 §4. One test, owner-approved (K7).
