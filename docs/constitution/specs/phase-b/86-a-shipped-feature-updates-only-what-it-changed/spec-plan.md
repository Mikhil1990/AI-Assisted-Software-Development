# Spec Plan: a shipped feature updates only what it changed — repo docs, repo ADRs, brain proposals, and §09 from real records

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U43** + **D19**, built as one ([ADR 0235](../../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) §5) — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0154](../../../../decisions/0154-the-architects-sections-are-captured-from-real-records-section-09-from-the-customers-own-decision-records-02-04-06-08-from-closed-features.md) (§1–§3 closed; §4 answered here) ·
[0235](../../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) (shipped only; one pass; repo docs + repo ADRs, no sign-off; brain on a card) ·
[0237](../../../../decisions/0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md) (a proposal waits on its card; §09 lists both kinds of record; §09 contradictions use the claim check).
Reads what U41 ([phase-b/84](../84-repo-docs-from-the-code/spec-plan.md)) and U42 ([phase-b/85](../85-the-brain-checked-against-the-code/spec-plan.md)) built.
**Status:** `partial` · 2026-10-01 · units U43 + D19 · all seven task files built; session D's `tasks/07` criteria 1–4 verified (test `1 passed`, help `--check` 0, rollup `--check` 0, map greps). **Not verified:** the live demo (criterion 5: the shipped close on app.vyomgrid.com after the owner's deploy of `abbfd20`; the close-without-shipping half has no second request to watch), the full `uv run pytest` (criterion 6, owner, baseline 691), `tasks/05` criterion 5 (waived, statement #59), `tasks/06` criterion 7's browser screenshots, Postgres, a real model's verdicts. Flips to `built` when the demo and the full run are recorded · no migration · one owner-approved test
**Request:** [05-product-brain-and-repo-docs-from-code](../../../requests/05-product-brain-and-repo-docs-from-code/request.md)

Moves the scenario's third sentence: *"And when a feature closes, only what it changed is updated in
both."* It also moves the Walk's "one closed request". The contract is request 05's
[§ U43 + D19](../../../requests/05-product-brain-and-repo-docs-from-code/contract.md) (C1–C18, acceptance
rows 1–11); nothing here re-decides it.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` → `tasks/02` | none | §09 drafted by code from the mirror's decision records and our repo-ADR pages, at the same moments as 01/03/12/11; §09 contradictions marked by the brain-claim check and shown on the §09 card |
| B | `tasks/03` → `tasks/04` | none | the `close-update` job, enqueued only by a shipped close; the merged-PR read; the repo-docs half rewriting only the pages the merged files touch; the repo-ADR page per merged repo |
| C | `tasks/05` → `tasks/06` | none | the brain half: proposals for 01/03/12/02/04/06/08 on cards that hold the text; approve writes and ratifies, reject writes nothing; claim marks on proposed 01/03/12 |
| D | `tasks/07` | none | the one approved test; help FAQ; `map/` F25 rows; the demo on personalAgent (shipped + killed) |

Order is strict: A → B → C → D. B's repo-ADR pages feed A's §09 when they exist (A reads both
sources from the start; with no repo-ADR page yet, §09 lists the mirror's records only). C's cards
read B's job. D proves all of them. Each task file's Evaluation Criteria are verified in full before
the next task in the group starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. The owner runs the full suite once at the end of
a session, not as a baseline before it (owner preference). A session records the count it finds and
says so if it differs. **One new test is owner-approved** (statement #47, K7):
`tests/test_close_update_leaves_other_closes_alone.py`, in `tasks/07`. No other test is added.

**Deploy:** pushing to `main` deploys app.vyomgrid.com; never without the owner asking (K8). The demo
(Shown on app.vyomgrid.com, personalAgent, Walk: admin, one closed request) is at the end of session D.

**Postgres:** every store function this spec calls already exists on both backends; no store function
is added. The owner runs Postgres with their own harness (as U41 VD21).

---

## Problem

Product setup writes the repo docs (U41) and the brain (01/03/12/11/05), and U42 checks the brain
against the code. After that, nothing updates either when a feature ships: a repo-docs page describing
a file the feature changed stays as it was until an admin clicks Re-run understanding, and what the
feature decided never reaches the brain. §02/04/06/08/09 have no source at all (ADR 0154 Context).

## Decisions Required Before Implementation

All closed 2026-09-30. Each row names where it landed.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~§09 source: which paths count; widen the mirror~~ | ~~repo evidence → contract C13, VD1; owner #45 → ADR 0237 §2~~ |
| ~~2~~ | ~~Where the close pass hooks in~~ | ~~repo evidence → C2, VD4~~ |
| ~~3~~ | ~~Workload class~~ | ~~ADR 0116 → C7, VD9~~ |
| ~~4~~ | ~~How a proposal renders on the card~~ | ~~owner #44 → ADR 0237 §1, C9, VD12~~ |
| ~~5~~ | ~~What "shipped" means; what a hand-close does~~ | ~~ADR 0235 §1, ADR 0188 → C1, VD4~~ |
| ~~6~~ | ~~Where the pass runs, which clone, what was merged, clone failure~~ | ~~ADR 0015/0153, ADR 0173/0230 precedents → C3–C5, C15, VD5–VD6~~ |
| ~~7~~ | ~~Repo-docs half: affected pages, re-linking, repo ADRs~~ | ~~C5, C6 → VD6–VD8~~ |
| ~~8~~ | ~~Brain half: sections, shapes, §06, version + card~~ | ~~C7–C11 → VD9–VD13~~ |
| ~~9~~ | ~~Does U42's check run on proposed text~~ | ~~ADR 0235 Consequences → C12, VD14~~ |
| ~~10~~ | ~~§09 trigger and truthful absence; code contradicting a record~~ | ~~ADR 0154 §1, owner #46 → ADR 0237 §3, C14, VD1–VD3~~ |
| ~~11~~ | ~~Idempotency and ordering~~ | ~~C11, C15 → VD11, VD15~~ |
| ~~12~~ | ~~Migration~~ | ~~C16 → none~~ |
| ~~13~~ | ~~Test budget~~ | ~~owner #47 → C17, VD16~~ |
| ~~14~~ | ~~Session split~~ | ~~§ Start here~~ |
| ~~15~~ | ~~Acceptance wording, demo, the killed case~~ | ~~owner #48 → C18, `tasks/07`~~ |

## Verified Decisions

- **VD1 — §09 is drafted by code from two sources** (ADR 0154 §1, ADR 0237 §2, C13). No model writes it.
  - **Customer records:** every connection's mirrored paths selected by `agent_core/repo_docs.py::_decision_records`
    (`:188-199`) — imported, not copied (N10). The mirror scope (`agent_core/agents/onboarding.py:80-160`)
    is not changed.
  - **Our repo ADRs:** every `repo_docs_pages` row whose `page_key` starts with `decisions/request-`
    (VD8), on every connection of the product.
  - **One entry per record**, in this order: customer records by path, then our pages by
    `page_key`. Each entry is one `##` heading (the record's title) followed by lines
    `Status: …`, `Date: …`, `Decision: <one line>`, `Record: <link>`.
    - Title = the first `# ` heading of the file, else the file name.
    - Status / Date = the first line starting `Status:` / `**Status:**` / `Date:` / `**Date:**`
      (case-insensitive), else `not stated`.
    - Decision = the first non-empty, non-heading line under the first heading containing
      `Decision` (case-insensitive), cut at 300 characters; else `not stated`.
    - Record = the mirror path (customer) or the repo-docs page key (ours).
  - *Note 2026-10-01 (owner #52, after session A):* each entry's four facts are rendered as a
    Markdown bullet list (`- Status: …`, `- Date: …`, `- Decision: …`, `- Record: …`) under its `##`
    heading, so they show on separate lines on the card and on Product. The `Decision:` bullet's text
    is still the claim `quote` (VD3). Nothing is deployed, so the one version bump this causes on the
    next run affects no signature.
  - *Note 2026-10-01 (code-lane fix, request-05 review finding 1):* for our own pages (`Record:`
    key `decisions/request-*`) the `Decision:` line is the page's `- Decided:` rows joined with `; `
    (cut at 300), `not stated` when there are none — the first-heading rule above read the page's own
    title and returned its `Serves:` URL. Customer records keep the rule above unchanged.
  - **No record anywhere in the product → no §09 row is written** (and none is deleted; no code
    deletes `baseline_sections` rows).
  - Written through `upsert_baseline_section` with `produced_by="decision_records"` and
    `input_digest` = sha256 of the rendered text, so unchanged records cost no version (the digest
    no-op at `agent_monitoring/db_sqlite.py:2961-2966`) and a changed list bumps the version and
    withdraws a pending §09 card through ADR 0168 unchanged.
  - `BASELINE_SECTIONS`, `PRODUCED_BY` (`agent_core/baseline_deriver.py:49-63`) and `SECTION_SHAPES`
    are **not** given a `09` entry: §09 is not model-drafted and not in the audit's document set
    (`agent_core/cli/audit.py:104` iterates `BASELINE_SECTIONS`).
- **VD2 — §09's trigger** (ADR 0135, C13). A new function `derive_section_09(conn, org_id, product_id)`
  in `agent_core/agents/product_import.py`, called at the end of `derive_product_sections_from_inputs`
  (`:959`) after the §11 block (`:1128-1135`). It therefore runs exactly when 01/03/12/11 are
  derived: a first read, a new repo, and Re-run understanding; never on a push or a `reread`.
- **VD3 — §09 contradictions** (ADR 0237 §3, C14). `agent_core/brain_claims.py` handles `09` beside
  `SECTIONS` (`:33`):
  - Claims are built **by code, no extraction call**: one `where` claim per §09 entry, `unit_key` = the
    entry heading, `quote` = the `Decision:` line's text. An entry whose decision is `not stated` has
    no claim.
  - They are checked by the existing VD4 citation call and code marks (phase-b/85 VD4), stored in
    `section_claim_checks` with `arc42_section="09"`, and returned by `return_flagged_signatures` like
    any other section.
  - The claim-actions route keeps refusing `09` (its allowlist is 01/03/12, `map/05` row). The card
    shows §09's `not_found` claims under the heading "The code docs say otherwise" with no controls.
  - Model key `brain_claims`, unchanged; at most one call per §09 version.
  - *Note 2026-10-01 (owner #51, after session A):* §09's candidate lines are picked more widely than
    U42's, because a decision and the docs usually name different things ("Postgres" vs "SQLite").
    `brain_claims.candidate_lines` gains a keyword `widen: bool = False`, passed `True` for §09 only:
    - a line also counts as sharing a word when one of its words (as `_words` splits them) and one of
      the claim's words have the same first 4 letters ("stored" / "storage");
    - after the overlap-ranked lines, every line of the connection's `contracts*` and `entry-points`
      pages is added in page order;
    - the caps are unchanged (`MAX_LINES_PER_CLAIM` 40, `MAX_LINES_PER_CALL` 200); lines cut by a cap
      are counted in `limits_json.candidates_cut`, never dropped silently.

    With `widen=False` (01/03/12) the candidates are byte-identical to U42's, so U42's verified marks
    stand. The AI still cites and code still verifies (phase-b/85 VD4).
- **VD4 — the trigger and the job** (C1, C2). In `agent_monitoring/api/_helpers.py::_approve_dossier_gate`,
  right after `_record_experience_entry(event="closed")` (`:4895-4898`), in its own `try/except` that
  logs and never raises: `db.create_job(conn, org_id, action="close-update",
  args_json=json.dumps({"argv": ["--org-id", org_id, "--dossier-id", dossier["id"]]}),
  initiated_by=resolved_by)`. New subcommand `agent-cli close-update` in `agent_core/cli/_main.py`,
  handled by `cmd_close_update` in a new module `agent_core/cli/close_update.py`.
  - The kill tail (`_helpers.py:7065-7082`), the recycle tail (`:7084-7106`), `api_close_dossier`
    (`agent_monitoring/api/_app.py:5339-5392`) and `_record_experience_entry` (`:4805-4852`) are not
    edited.
- **VD5 — what was merged** (C3, C4). `cmd_close_update` reads `_helpers.request_pr_links(dossier)`
  (`:4385`). For each link it parses the PR (`agent_core/integrations/github_pr.parse_pr_url`), finds the
  org's connection for that repo, resolves the App token with `git_credentials.resolve_git_credential`
  (as `agent_core/cli/pipeline.py:220-232` does), and reads `github_api.get_pull_request` (`:55`).
  - `merged` true → its changed files come from one new read-only function
    `github_api.list_pull_request_files(token, owner, repo, pr_number) -> List[dict]`
    (`{filename, status}`), the same `/files` call `fetch_pr_diff_via_api` makes (`:84-88`), paginated.
  - `merged` false, no connection, or no token → that PR is skipped and named in the output line
    `skipped <pr_url>: <not merged | no connection | no GitHub token>`.
  - No merged PR at all → the repo-docs half (VD6–VD8) does nothing and the job prints
    `nothing merged for this request yet — Re-run understanding after merging`. The brain half (VD9–VD14)
    still runs.
- **VD6 — the repo-docs half** (C5). For each connection with at least one merged PR, in connection-id
  order, `cmd_close_update` calls `cmd_onboard_repo(argparse.Namespace(…, trigger="reread",
  reindex=True, rewrite_stale_repo_docs=True, extra_repo_docs_pages=[…]))` in-process, exactly as
  `_reread_stale_repos` does (`agent_core/cli/onboard.py:999-1002`).
  - `extra_repo_docs_pages` = for each merged file with `status == "added"`, the longest stored
    `folders/<p>` page key whose `<p>` is a prefix of the file's folder; files under no folder page add
    nothing. It is read with `getattr` (like `rewrite_stale_repo_docs`, `onboard.py:390`) and passed to
    `run_repo_docs_step(..., also_pages=…)`.
  - `run_repo_docs_step` (`agent_core/repo_docs.py:754-780`) gains the keyword `also_pages: tuple = ()`.
    Its rewrite condition becomes `rewrite_stale and not write_pages and (detail["pages_stale"] or
    also_pages)`, rewriting `sorted(set(pages_stale) | set(also_pages))`. With `also_pages=()` its
    behaviour is byte-identical to today.
  - Re-linking and link checking are U41's, unchanged (`check_repo_docs_links`, `:114-144`).
  - The link check marks pages linking to files changed on the default branch since the last read,
    whether or not this request changed them. Those are rewritten too, because the click does the same
    (Review Note 3).
  - *Note 2026-10-01 (owner #55, after session B):* an added file's folder page is put in
    `extra_repo_docs_pages` only when it was last written from a commit **before** the merge. For each
    candidate page with a stored `commit_sha`, `cmd_close_update` calls one new read-only function
    `github_api.compare_commits(token, owner, repo, base=<merge_commit_sha>, head=<page commit_sha>)`
    (`GET /repos/{o}/{r}/compare/{base}...{head}`); a `status` of `ahead` or `identical` means the page
    already reflects the merge, so it is skipped. A page with no `commit_sha`, or a compare that fails,
    is kept in the set (a rewrite, never a silent skip of a needed one). The per-run clone is depth 1, so
    git history is read from GitHub, not the clone. Pages the link check marks stale are rewritten as
    before. This is what makes VD15's "a second run rewrites no page" hold.
- **VD7 — failure of the repo-docs half** (C15). A repo whose re-read fails keeps its pages as they
  were (U41's one-transaction write, `db_sqlite.py:3794`), records `repo_docs` = `error` on that
  connection as `_reread_stale_repos` does (`onboard.py:1005-1018`), and the job continues with the next
  repo and the brain half, then exits 1 listing each failed repo.
- **VD8 — repo-ADR pages** (C6, ADR 0231 §4). After a repo's re-read succeeds, `cmd_close_update`
  writes one page per merged connection through `replace_repo_docs_pages(...,
  only_page_keys=["decisions/request-<first 8 hex of dossier id>", "decisions"])`.
  - **Source:** the dossier's latest `feature_spec` packet with `status = 'signed'`
    (`db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id, type="feature_spec")`,
    `db_sqlite.py:4666`). No signed `feature_spec`, or no `decisions_verified` rows → no page.
  - **Body, by code, no model:** `# Decisions for request "<request title>"`, a first line
    `Serves: <request page URL>`, then one `## <question>` per `decisions_verified` row with lines
    `Decided: <answer>`, `Decided by: <closed_by_persona>`, `Alternatives considered: <each
    alternatives_considered entry, or "none recorded">`, and `Changes: <each page key this close
    rewrote for the repo, as a checked link>`.
  - The body passes `repo_docs.assert_storable(body, read_files={})`; on `UnstorableText` the page is
    not written and the job exits 1 naming it.
  - *Note 2026-10-01 (owner #56, after session B):* the signed spec does not tie alternatives to a
    decision, so the list appears **once**, as a `## Alternatives considered for this request` section
    right after the `Serves:` line (or "none recorded"). The per-decision `Alternatives considered:`
    line is removed; each decision keeps `Decided:`, `Decided by:` and `Changes:`.
  - *Note 2026-10-01 (correction, after session B):* with `read_files={}`, `assert_storable` checks
    fenced code lines and secret-shaped assignments only. Its copied-line check has nothing to compare
    against, because the body is built from the signed spec, not from repo files. That is the intended
    protection here (ADR 0232 §2): no fenced code and no secret reaches a repo-ADR page.
  - The `decisions` index page is regenerated by `build_code_pages` with our pages listed after the
    customer's records (`repo_docs.py:411-420`, extended). It is created when either source exists.
  - **Surviving a full write:** `write_repo_docs_pages` without `only_pages` (first read, new repo)
    reads the stored `decisions/request-*` pages and their links and passes them into
    `replace_repo_docs_pages` unchanged. Their `content_hash` is equal, so they are neither updated nor
    deleted (`db_sqlite.py:3811`, `:3859`).
  - `origin` of our pages is `close`.
- **VD9 — the brain half's pass** (C7). After the repo-docs half, `cmd_close_update` calls
  `propose_close_amendments(conn, org_id, product_id, signed_record: str, client=None) -> dict` in a new
  module `agent_core/close_proposals.py`. That module imports only `agent_monitoring.db`,
  `baseline_ops`, `brain_claims` and the model client — never `agent_monitoring.api` (architecture
  review 2026-09-30 #1). `cmd_close_update` builds `signed_record` and, per proposal, the card's `diff`
  through `_helpers` (the `agent_core/cli/pipeline.py` precedent) and opens the cards (VD11).
  - **Model:** agent key `baseline_deriver` (class D), unchanged config. One call per candidate
    section, at most 7 calls.
  - **Inputs:** `signed_record`, the text `cmd_close_update` renders from `_helpers._assemble_decision_record` (`:7424`),
    the ratified dossier sections as `_experience_snapshot` lists them (`:4749-4803`), the signed
    `feature_spec` payload, and the stored session digest's `digest_markdown` when present. Plus the
    candidate section's current text, or empty.
  - **Output:** the anchored change list of ADR 0170 for that section's shape (`baseline_ops.validate_ops`,
    `apply_ops`, `agent_core/baseline_ops.py:150`). Every op's `evidence` must appear verbatim
    (whitespace-normalised) in the signed-record input; an op that fails this is dropped and counted.
    `apply_ops` leaving the text unchanged, or no op left → no proposal for that section.
  - **2026-10-04 note ([ADR 0251](../../../../decisions/0251-the-close-reads-the-merged-code-as-a-second-source-and-the-code-wins-over-the-signed-record.md)):** the input also carries the merged code (diffs and the re-read repo-docs pages), and `evidence` may be a line of either text; where they disagree the code wins.
  - **Candidates:** `01`, `03`, `12`, `02`, `04`, `06`, `08`. Never `05`, `07`, `09`, `10`, `11`.
  - **Prompts:** new prompt pack `agent_core/prompts/close_proposals/` (`system.md` carrying
    `<!-- prompt_version: 1 -->`, `propose.md`). No other pack is edited (K9).
- **VD10 — shapes for 02/04/06/08** (C8). `agent_core/baseline_ops.py::SECTION_SHAPES` (`:364-370`)
  gains exactly:
  - `"02": ProseShape(("Technical Constraints", "Organizational Constraints", "Conventions"))`
  - `"04": ProseShape(("Technology Decisions", "Top-level Decomposition", "Approaches to Quality Goals", "Organizational Decisions"))`
  - `"06": ProseShape(("Runtime Scenarios",))`
  - `"08": ProseShape(("Domain Concepts", "Design Patterns", "Operational Concepts"))`

  `REPAIR_PROMPTS` is derived and does not change (all use `prose-repair`). The §06 prompt instructs
  one line per scenario linking to the repo-docs workflow page by key, never restating its steps
  (ADR 0231 amendment, "One home").
- **VD11 — opening the card** (C11). For each section with a proposal:
  - **Skip** if any `section_ratification` approval (any status) for that product and `arc42_section`
    carries `close_proposal.dossier_id` equal to this dossier.
  - Otherwise `create_section_ratification_approval(conn, org_id, baseline_section_id=<the row's id, or
    a new uuid4 when no row exists>, arc42_section=…, target_version=<current version, or 0>,
    persona=SECTION_ACCOUNTABLE_PERSONA[section], assigned_to=…, extra_patch_data={"close_proposal":
    {…}})`. `assigned_to` and the substitute flag follow `api_open_section_ratification`'s rule
    (`_app.py:2814-2822`, `_resolve_org_persona_assignee`).
  - `close_proposal` = `{dossier_id, request_title, product_id, proposed_text, before_text,
    evidence: [lines], dropped_ops, claim_checks (VD14, 01/03/12 only, else null)}`.
  - The section row is **not** written at close.
- **VD12 — approve and reject a proposal** (ADR 0237 §1, C9, C10). `_helpers.py`'s resolve dispatch
  (`:6562-6563`) routes a `section_ratification` whose `patch_data` has `close_proposal` to a new
  `_approve_close_proposal(conn, approval, org_id, resolved_by)`. After the existing
  `_require_section_ratification_approver`, it runs, in order:
  1. Read the section by product and `arc42_section`. If its `version` (0 when absent) differs from
     `target_version`, raise the same `ValueError` wording `_approve_section_ratification` uses
     (`:4975-4980`). Nothing is written.
  2. `db.update_approval_patch_data` (`db_sqlite.py:956`): set `target_version` to that version + 1.
     The ADR 0168 withdraw inside the upsert then skips this card (`target >= new`, `:3033-3034`).
  3. `db.upsert_baseline_section(id=<patch_data baseline_section_id>, product_id=…, arc42_section=…,
     text=proposed_text, produced_by="close:<dossier_id>", input_digest=None)`.
  4. `staleness.recompute_section_staleness(conn, org_id, repo_connection_id=product_id,
     arc42_section=…, current_version=<new version>)`, unchanged. It stales older signatures, and
     `find_open_section_ratification` finds this card open, so it opens no duplicate for this persona.
  5. VD14's marks copy (01/03/12), then `_approve_section_ratification`, unchanged: ratify, resolve,
     snapshot.

  A failure after step 3 leaves the section at the new version with this card still `pending` at
  that version, so pressing Approve again completes it (Review Note 7).

  **Reject** of a card with `close_proposal` runs the approver check and `resolve_approval(...,
  status="rejected")` and returns. It does not call `withdraw_product_notes` (the note withdrawal at
  `:6666-6675` is for send-back of a drafted section). The section, its version, its signatures and its
  notes are unchanged.
- **VD13 — the card** (ADR 0113, ADR 0237 §1). Only `Approvals.tsx`'s `isSectionRatification` branch
  changes. When `patch_data.close_proposal` is present:
  - The heading reads "Proposed after <request title> shipped" (link to the request).
  - It shows the signed-record lines (`evidence`), then **Before → After** rendered by the server's
    `prose_diff` (`_helpers.py:2589`) stored as `close_proposal.diff` at card open. The first version
    of a section reads "No text yet" on the Before side.
  - Then the full proposed text, then — 01/03/12 only — `ClaimChecksPanel` with
    `close_proposal.claim_checks` and its keep/remove controls hidden.
  - The section fetch's `404` (no row yet) is not an error for such a card. The version-mismatch rule
    compares `target_version` with the row's version, or 0.
  - `SectionDelta`, the §11 digest `Reveal`, every other card type, `Dossier.tsx` and the request page
    are not changed.
- **VD14 — claim marks on a proposal** (ADR 0235 Consequences, C12). For 01/03/12, before the card
  opens, `cmd_close_update` runs U42's extraction and checks on the proposed text through one
  new function `brain_claims.check_text(conn, org_id, product_id, arc42_section, text, client) -> dict`
  that returns `{claims_json, limits_json, docs_fingerprint}` and writes nothing. `check_brain_claims`
  is refactored to call it for its own per-section body; its behaviour is unchanged. On approve (VD12
  step 5) the marks are inserted with `insert_section_claim_check` for the new version with
  `checked_at` = now, which is earlier than the signature's `resolved_at`, so
  `return_flagged_signatures` never returns this signature for them. A check that fails puts
  `claim_checks = {"error": "<reason>"}` on the card ("Couldn't check: …"), and the card still opens.
  - *Note 2026-10-01 (session A, recorded after the fact):* `check_text` as built takes four more
    keyword-only inputs — `claims` (a reused or code-built claim set, which skips extraction; used by
    §09 and by `check_brain_claims`'s reuse path so kept-as-plan actions survive), `dropped`, `docs`
    and `model` (one shared repo-docs load and model per run). Defaults give the signature above. Output
    was confirmed identical to `check_brain_claims` before the refactor on seeded data.
- **VD15 — idempotency and failure** (C11, C15).
  - A second `close-update` on the same dossier rewrites no page (content hashes equal), writes no
    repo-ADR page (equal hash), and opens no card (VD11 skip).
  - A dossier closed twice through the approve path enqueues a second job, which is a no-op for the
    same reason.
  - One section's model failure (`LLMEmptyContentError`, no credentials, unparseable reply) opens no
    card for that section; the others proceed; the job exits 1 naming it.
  - The job's output is one JSON line `{repos_updated, pages_rewritten, repo_adr_pages, cards_opened,
    skipped, failures}`, with exit 0 only when `failures` is empty.
  - The close, the experience entry, compile-skills and the session digest are written before the job
    exists, so nothing the job does can undo or block them.
- **VD16 — the one test** (owner #47, K7). `tests/test_close_update_leaves_other_closes_alone.py`, in
  `tasks/07`, with the model stubbed. On a seeded product and dossier:
  - after a kill, an admin hand-close and a recycle, the `jobs` table holds no `close-update` row, and
    `baseline_sections`, `approvals` and `repo_docs_pages` rows are identical to before;
  - after a shipped close whose stub proposes no op, `cmd_close_update` opens 0 cards and changes no
    `baseline_sections` row.
- **VD17 — help** (ADR 0232 §4's wording rule). `docs/help/roles-and-reviews.md` gains one FAQ after
  "Why are some lines flagged on a sign-off card?" (`:263`): **"Why did a sign-off card appear after a
  request shipped?"** It says that a shipped request can propose a change to a product write-up, the
  text changes only when the owner signs, rejecting changes nothing, and the repo docs update by
  themselves for the files the request's merged PRs changed. Re-render with
  `scripts/render_help_docs.py --write`.

## Existing System Fit

**Reused, not rebuilt:**
- the Re-run click's re-read, `cmd_onboard_repo(trigger="reread", rewrite_stale_repo_docs=True)`;
- U41's link check, scoped write, `assert_storable`, `_decision_records`;
- the App's read-only PR reads (Check deployment, PR review);
- the job queue (`db.create_job`) and `agent-cli` dispatch;
- ADR 0170's `apply_ops`, `ProseShape`, `GlossaryShape`;
- the ratify path (`_approve_section_ratification`), ADR 0168's withdraw, `recompute_section_staleness`;
- U42's check, table and panel;
- `prose_diff`;
- the Re-sign route's assignee rule.

**New:** one job command and module, one proposals module and prompt pack, one GitHub read function,
four shapes, one resolve branch, one card sub-branch, one §09 function, one test. No new service,
datastore, queue, table or migration.

## Blast radius

**CHANGE** rows name who else reads the thing and how each is kept unaffected. **LEAVE ALONE** rows
name the criterion that proves it. Each task file repeats the rows it touches.

| Surface | Path:line | Verdict | Why, and how neighbours stay unaffected |
|---|---|---|---|
| Closing go/no-go | `agent_monitoring/api/_helpers.py:4855-4898` (`_approve_dossier_gate`) | CHANGE | One enqueue after the `closed` entry, own try/except. `tasks/03` criteria 1–3: kill/hand-close/recycle enqueue nothing; an enqueue failure still closes. |
| Kill, recycle, hand-close, experience entry | `_helpers.py:7065-7106`, `_app.py:5339-5392`, `_helpers.py:4805-4852` | LEAVE ALONE | `git diff` of those ranges empty; `tasks/03` criterion 2, `tasks/07` test. |
| compile-skills, write-session-digest, benchmark drift | `_helpers.py:4843-4850`, `:7540-7582`, `:4884-4891` | LEAVE ALONE | `tasks/03` criterion 3: the same jobs rows as before the change for one close. |
| `agent-cli` dispatch | `agent_core/cli/_main.py` (new `close-update` parser) | CHANGE | One new subcommand; `validate_job_argv` (`:72-82`) accepts it; no other parser changes. |
| Close job | `agent_core/cli/close_update.py` (new) | CHANGE | No existing caller. |
| GitHub reads | `agent_core/integrations/github_api.py` (new `list_pull_request_files`; new `compare_commits`, VD6 note 2026-10-01) | CHANGE | Read-only GETs (ADR 0153); existing functions untouched. |
| Re-read wiring | `agent_core/cli/onboard.py:384-392` (`write_repo_docs` closure), `agent_core/repo_docs.py:754-780` (`run_repo_docs_step`) | CHANGE | `also_pages=()` default; `tasks/03` criterion 6: the click's re-read and a push re-read write the same pages as before. |
| Full repo-docs write | `agent_core/repo_docs.py:718-735` (`write_repo_docs_pages`), `:284-466` (`build_code_pages`, decisions index `:411-420`) | CHANGE | Carries `decisions/request-*` pages through; `tasks/04` criterion 4: first read keeps them byte-identical; every other page as before. |
| Repo-docs store | `agent_monitoring/db_sqlite.py:3794-3859`, Postgres twin `db_postgres.py:2728-2798` | LEAVE ALONE | Called, not edited. |
| Part descriptions | `agent_core/repo_docs.py:738-751` (`part_summary`) | LEAVE ALONE | A rewritten folder page updates `summary`; the next understanding run carries it to §05 as U41 decided. |
| §09 derivation | `agent_core/agents/product_import.py:959` (+ new `derive_section_09`) | CHANGE | Runs after §11; 01/03/12/11 bodies unchanged; `tasks/01` criterion 5: their rows identical. |
| Drafting registries | `agent_core/baseline_deriver.py:49-63` | LEAVE ALONE | No `09` entry (VD1). |
| Brain claims | `agent_core/brain_claims.py:33`, `:493` (`check_brain_claims`), new `check_text` | CHANGE | `09` handled by code-built claims; `check_brain_claims` refactor keeps its output; `tasks/02` criterion 5 re-runs U42's acceptance on 01/03/12. |
| Claim-actions route | `agent_monitoring/api/_app.py:2918` | LEAVE ALONE | Still 01/03/12 only. |
| Shapes | `agent_core/baseline_ops.py:364-370` | CHANGE | Four new keys; existing five untouched; `tasks/05` criterion 6. |
| Proposals | `agent_core/close_proposals.py`, `agent_core/prompts/close_proposals/` (new) | CHANGE | No existing caller; no other prompt pack edited (K9). |
| Resolve dispatch + approve/reject | `_helpers.py:6562-6563`, new `_approve_close_proposal`; reject branch `:6647-6680` | CHANGE | Only cards with `close_proposal` take the new path; `tasks/06` criterion 5: an ordinary section card approves and rejects exactly as before. |
| Ratify, withdraw, staleness | `_helpers.py:4960-4995`, `db_sqlite.py:2914-3041`, `agent_monitoring/staleness.py:66-111` | LEAVE ALONE | Called in order, not edited; `git diff --stat agent_monitoring/staleness.py agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` empty. |
| Sign-off card | `agent_monitoring/frontend/src/pages/Approvals.tsx` (`isSectionRatification` `:299`, panel `:916-941`) | CHANGE | Sub-branch on `close_proposal`; other cards' DOM unchanged (`tasks/06` criterion 6). |
| `/approvals/{id}/delta`, `SectionDelta` | `_app.py:4561-4620`, `SectionDelta.tsx` | LEAVE ALONE | Not rendered for a proposal card; unchanged for others. |
| Request page, Dossier, Inbox rule | `_helpers.py:2605-2629` (`_merge_baseline_fields`), `Dossier.tsx`, ADR 0211 | LEAVE ALONE | Proposal cards are product-level section cards (`run_id` NULL) like every other; `tasks/06` criterion 7. |
| Who-to-ask | `agent_monitoring/benchmark.py:94-104` | LEAVE ALONE | Reads the ratification written by the unchanged ratify path. |
| Doc mirror scope + readers | `agent_core/agents/onboarding.py:80-160`; readers `product_import.py:586`, `:644`, `cli/audit.py:93`, `repo_docs.py:305` | LEAVE ALONE | Not widened (C13). |
| Wiki pages | `agent_monitoring/api/_wiki.py:42-62` | LEAVE ALONE | Nothing is stored there. |
| Config | `config/local.json`, `config/config.example.json` | LEAVE ALONE | Reuses `baseline_deriver`, `repo_docs`, `brain_claims`. |
| Help, map | `docs/help/roles-and-reviews.md`, `map/01` F25, `map/03`, `map/04`, `map/05` | CHANGE | `tasks/07`. |

## Boundaries and deferrals (recorded, not decided here)

- **Top-level `adr/` folders** are not mirrored (C13); such a customer gets no §09 from them.
- **Pushes outside a request** (A7) stay out of scope for request 05 (#20–#21).
- **Section B** decides which later steps read the repo ADRs.
- **Postgres** is run by the owner's harness (U41 VD21).

## Review Notes — regressions that pass a naive reading of the criteria

Devil's-advocate pass: for each close ending, each touched section and each backend, the regression that
would still meet a loosely read criterion.

1. **Kill counted as shipped.** A trigger placed in `_record_experience_entry`, or keyed on
   "dossier closed", fires on the admin hand-close too (it calls `close_dossier`, `_app.py:5375`).
   `tasks/03` criterion 2 counts jobs after each of the four endings.
2. **Recycle writes nothing but still enqueues.** A job that no-ops on a recycled dossier "changes
   nothing" yet runs a model call. Criterion 2 counts `jobs` rows, not only effects.
3. **"Only what it changed" read as "only this PR's files".** The re-read's link check also marks pages
   whose files changed on the default branch for other reasons since the last read. They are rewritten
   because they are out of date — the click does the same. The demo must compare against the page list
   the job prints, not against the PR's file list alone.
4. **An unmerged PR read as merged.** A PR link that exists is not a merge. VD5 reads `merged`;
   `tasks/03` criterion 5 uses an unmerged link.
5. **Our repo ADRs deleted by the next first read.** `replace_repo_docs_pages(only_page_keys=None)`
   deletes every page the pass did not produce (`db_sqlite.py:3859`). `tasks/04` criterion 4 runs a full
   write after a close.
6. **A proposal that is really a redraft.** A pass that rewrites §01 wholesale "proposes a change". VD9's
   verbatim-evidence rule and `tasks/05` criterion 3 (a no-change record opens nothing) catch it.
7. **Approve half-done.** Step 3 committed, step 5 failed: without step 2 the ADR 0168 withdraw would
   have withdrawn this very card, leaving new unsigned text and no card. `tasks/06` criterion 3 checks
   the card is still pending at the new version after an injected failure.
8. **A duplicate card after approve.** `recompute_section_staleness` opens a fresh gate per staled
   persona unless one is open. Calling it after `_approve_section_ratification` (card resolved) opens a
   second card for the signer. VD12 calls it before; `tasks/06` criterion 2 counts open cards = 0.
9. **A fresh signature returned by U42.** Without VD14's marks copy, the next understanding run finds no
   row for the new version, checks it, and `return_flagged_signatures` returns the signature the signer
   made while looking at the flags. `tasks/06` criterion 4.
10. **Reject that withdraws notes.** The existing reject branch withdraws a section's product notes.
    For a proposal nothing was sent back; VD12 skips it. `tasks/06` criterion 1.
11. **§09 with our pages but no customer records.** "No records → no row" must count both sources.
    `tasks/01` criterion 3 seeds only a repo-ADR page.
12. **§09 entering the audit.** Adding `09` to `BASELINE_SECTIONS` would change the audit's document
    hash and every cached promise extraction. VD1 keeps it out; `tasks/01` criterion 6.
13. **`check_brain_claims` refactor changing U42.** `tasks/02` criterion 5 re-runs U42's personalAgent
    acceptance and requires identical marks.
14. **Postgres.** No store function is added or edited, so parity holds by construction; the owner's
    harness runs the new paths on Postgres (not verified here).
15. **§06 restating the workflow pages.** A proposal that copies steps into §06 duplicates the repo
    docs. The §06 prompt links by page key; `tasks/05` criterion 5 greps the proposal for `workflows/`.
16. **Two couplings the code will not show** (architecture review 2026-09-30, watch). The repo-ADR
    `Changes:` line reads `pages_rewritten` from U41's `repo_docs` step detail. And repo-ADR pages
    survive a full write only because `write_repo_docs_pages` is the sole caller of
    `replace_repo_docs_pages(only_page_keys=None)` (`agent_core/repo_docs.py:730`). `tasks/07`'s
    `map/03` row names both, so a later change to either sees the dependency.

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C13 | 1 | `tasks/01` | 1–3 |
| C14 | 2 | `tasks/02` | 2 |
| C1, C2 | 3 | `tasks/03` | 1–3 |
| C5 | 4 | `tasks/03` | 4 |
| C3, C4 | 5 | `tasks/03` | 5 |
| C6 | 6 | `tasks/04` | 1–4 |
| C7, C11 | 7 | `tasks/05` | 1–3 |
| C11, C15 | 8 | `tasks/05` | 4 |
| C9, C10, C12 | 9 | `tasks/06` | 1–4 |
| C17 | 10 | `tasks/07` | 1 |
| C18 | 11 | `tasks/07` | 5 |

## Constitutional Alignment

One job, one module per half, one prompt pack, one GitHub read, four shapes, one resolve branch and one
card sub-branch, each justified above (A5, N11). No new service, datastore, queue, table or framework
(N9). No store function added (A7 holds trivially). Model output is applied only through code-checked
change lists and code-rendered pages (A8, ADR 0006). Models are reached through `LLMClient` with
existing config keys (A6, N3, N4). The seam-shaped change — a sign-off card that holds text — is carried
by ADR 0237 §1 (K1). Servers read the customer's repo only (ADR 0153); the hosted API only enqueues
(ADR 0015). One test, owner-approved (K7).
