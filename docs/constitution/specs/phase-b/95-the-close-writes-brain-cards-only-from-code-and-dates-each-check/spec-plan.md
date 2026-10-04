# Spec Plan: The close writes brain cards only from code — behaviour changes and corrections — and dates each section's last check against code

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U52** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0253](../../../../decisions/0253-the-close-writes-a-brain-card-only-for-a-code-backed-behaviour-change-or-a-wrong-claim-and-each-section-shows-when-it-was-last-checked-against-code.md) (amends 0235 §4, 0251 §3/§6) ·
builds on [0252](../../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §7, [0251](../../../../decisions/0251-the-close-reads-the-merged-code-as-a-second-source-and-the-code-wins-over-the-signed-record.md) (the merged diff), [0237](../../../../decisions/0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md) §1, [0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md), [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md).
**Status:** `partial` · 2026-10-04 · unit U52 · decisions closed 2026-10-04 (read-back ✓ 2026-10-04) · both sessions built, uncommitted (A is `a71f5b9`), one migration (0072), no new test. Session B `tasks/02` criteria 1–7 verified on scratch SQLite and a local stack. **Open:** the owner's demo (`tasks/02` criterion 9, waits for a deploy and plugin release the owner asks for). **Not verified:** Postgres (setter written, no live run), a real model's ops, a live merged PR, the full `uv run pytest` (two `test_onboard_repo_local_reporting.py` tests fail on `HEAD` too, unrelated).
**Request:** none — the ADR 0209 §1 exception (ADR 0252 §11).

Last of four: [92](../92-design-ends-with-an-evidence-page/spec-plan.md) → [93](../93-local-claude-code-mode-a-and-the-build-record/spec-plan.md) → [94](../94-retire-the-web-apps-brain-claim-check/spec-plan.md) → **95**.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-brain-cards-only-from-the-diff-or-a-wrong-claim.md) | none | the close keeps an op only when the merged diff or a Mode A finding backs it; each op is labelled behaviour or correction on the card; repo-docs pages named by wrong claims are rewritten |
| **B** | [`tasks/02`](tasks/02-each-section-shows-when-it-was-last-checked-against-code.md) | `0072` (one column) | each brain section stores and shows "Not checked against code since <date>" or "Never checked against code"; help, map, owner demo |

Order is strict: A → B. **Lands after** spec 93 (the build record) and spec 94 (no claim check in the close).
**Test baseline:** whatever spec 94 leaves. No new test (K7).

---

## Problem

- The close keeps an op whose evidence is a line of the signed record
  (`agent_core/close_proposals.py:83-114`; prompt `agent_core/prompts/close_proposals/system.md:10-12`). The
  spec's words become brain text even when the code differs.
- A brain statement Mode A found wrong, in code this feature did not change, has no path to the brain (fault A3).
- `baseline_sections` has no check date (`agent_monitoring/migrations/versions/0017_baseline_sections.py:33-46`).
  `updated_at` moves on any refresh (`db_sqlite.py:3016-3029`).

---

## Decisions Required Before Implementation

All closed 2026-10-04.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~"Brain only if important"~~ | ~~owner R11 → ADR 0253 §2 → VD1~~ |
| ~~2~~ | ~~A wrong claim where the code did not change~~ | ~~owner Q1 → ADR 0253 §2 → VD2~~ |
| ~~3~~ | ~~Sections the close may write~~ | ~~owner R6 → ADR 0253 §3 (already `CANDIDATE_SECTIONS`)~~ |
| ~~4~~ | ~~The per-section date~~ | ~~owner R13, C6 → ADR 0253 §5 → VD5–VD7~~ |

---

## Verified Decisions

**VD1 — the evidence rule.** `propose_close_amendments` keeps an op only when its `evidence` (normalised as
`_norm`) is a substring of either:
- the merged code text (the ADR 0251 diff and pages) → label `behaviour`;
- a finding block for this section (VD2) → label `correction`.

Code assigns the label from where the evidence was found; the model's own label, if any, is ignored. An op
backed only by the signed record is dropped and counted in the job output (`dropped_record_only: N`). The
signed record still goes into the prompt, for wording. The backticked-identifier check
(`agent_core/baseline_ops.py:159-175`) still applies.

**VD2 — findings from local Mode A.** `cmd_close_update` reads `build_records` from `_assemble_decision_record`
(spec 93 VD4), not from digest text. Each `evidence_results` entry with `result == "wrong"` is joined to its
evidence item (the dossier's signed `feature_spec` payload, `evidence.items`, by `id`), giving `ref` and `quote`.
- `ref` is a brain section in `CANDIDATE_SECTIONS` → it goes to that section's proposal call as a finding block:
  `Finding E3 — the brain says: "<quote>" — the code: <code_ref> — <note>`.
- `ref` is a repo-docs page → the page key is added to `extra_repo_docs_pages` of the close's re-read
  (`agent_core/cli/close_update.py:356-367`), so it is rewritten from code.
- `ref` is a brain section outside `CANDIDATE_SECTIONS` (05, 07, 09, 10, 11) → nothing more. It stays in the
  digest's build record.

**VD3 — which sections are called.** When a merged diff exists, every section in `CANDIDATE_SECTIONS` is
called, as today. When none exists (ADR 0251 §5 case), only sections with a finding block are called. A section
with neither is not called.

**VD4 — the card.** One card per section per request, as today (`close_update.py:276-299`). The card's
`close_proposal.ops[]` each carry `label`. `agent_monitoring/frontend/src/pages/Approvals.tsx`'s close-card
renderer shows a "Behaviour change" or "Correction" tag on each op, and the op's evidence line. Copy in `copy.ts`.
A person signs the card (ADR 0035); nothing blocks (ADR 0039).

**VD5 — the date column (migration 0072).** `baseline_sections.code_checked_at` (text, nullable, ISO-8601 UTC).
`down_revision = "0071_drop_section_claim_checks"`.

**VD6 — who sets it.** `cmd_close_update`, at a shipped close, for every brain section (any of 01–12, including
05/07/09/10/11 — checking is not writing) that is the `ref` of at least one `evidence_results` entry of any
result. Value = the close job's time. A new store function `set_section_code_checked_at(conn, org_id, product_id, section, at)`
on both backends updates only that column. It never changes `version`, `content_hash`, `status`, `ratified_*`
or `updated_at`. A section with no row is skipped.

**VD7 — where it shows.** The section read routes return `code_checked_at`. Every place the brain shows a
section's status (`agent_monitoring/frontend/src/pages/product/sections.tsx`, and the section sign-off card in
`Approvals.tsx`) shows "Not checked against code since <date>" (the owner's wording, R13) or "Never checked
against code" when null. Copy in `copy.ts`.

**VD8 — prompt pack.** `agent_core/prompts/close_proposals/` goes to `prompt_version: 3`. The system rule
"Propose an op only where the signed record states a change" becomes: propose an op only where the merged code
shows a change to behaviour the section states, or a finding shows the section is wrong; quote that line as
evidence.

**VD9 — no silent zero (added 2026-10-04, owner "A" after the risk review).** When the request has a merged PR
but the merged code could not be read (a GitHub error, or no file has a `patch`), the close never treats that
as "no change". It proposes no behaviour op (as VD3's no-diff case), still runs correction findings, and says
why in two places:
- the job output: `merged code not read: <reason>`;
- one line on the request's brief through the existing `db.append_dossier_feature_brief` (the helper the
  "build finished" line uses, `agent_monitoring/api/_app.py:2575-2600`): "Close update could not read the merged
  code (<reason>). No behaviour cards were proposed."

Every close run also prints one summary line:
`close-update: <cards> cards; behaviour ops <n>; correction ops <n>; dropped_record_only <n>; merged code <read|not read|no PR>`.

*Note 2026-10-04 (owner, session A):* a PR link the close cannot check at all — no repo connection or no
GitHub token — counts as `not read`, with its reason and the brief line, never as `no PR`. When one repo's
diff is read and another's is not, behaviour ops backed by the read diff are kept; the summary still says
`not read`, and the brief line names what was missed. A wrong repo-docs claim in a repo with no merged PR starts
no re-read; the output prints `repo-docs page <key> not rewritten: no re-read ran for its repo`.

---

## Existing System Fit

- Close proposal and filter: `agent_core/close_proposals.py:61-117`. Card loop: `agent_core/cli/close_update.py:260-322`.
- Merged code text: `close_update.py:219-257`. Repo-docs re-read: `:356-367`.
- Decision record: `agent_monitoring/api/_helpers.py:8024` (with spec 93's `build_records`).
- Section store: `db_sqlite.py:3016-3085` (upsert), Postgres twin.

---

## What stays unchanged, and how it is proven

| Unchanged | Proof |
|---|---|
| Repo docs always rewritten at a shipped close | stale pages still rewritten on a stub close (`tasks/01` criterion 5) |
| The close never writes 05, 07, 09, 10, 11 | `CANDIDATE_SECTIONS` unchanged; a finding on §05 opens no card (`tasks/01` criterion 4) |
| One card per section per request; approve writes the section | existing gate kept (`tasks/01` criterion 6) |
| A request with no build record and no diff | 0 calls, 0 cards (`tasks/01` criterion 3) |
| Setting the date never touches text, version or signature | before/after row compare (`tasks/02` criterion 3) |
| Inbox one row per request (ADR 0211) | `tasks/02` criterion 6 |

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **Trusting the model's label.** The label must come from where the evidence string was found.
2. **Keeping signed-record ops "just in case".** They must be dropped and counted.
3. **Reading findings by parsing digest markdown.** Use the structured `build_records`; digest text may be
   edited by a person (`PATCH /api/sessions/{id}/digest`).
4. **A correction card for §05/§09.** The close never writes those.
5. **Setting the date through the upsert.** The upsert bumps `updated_at`/version; use the targeted function.
6. **Setting the date only for wrong results.** Every tested statement counts, confirmed ones too.
7. **Two cards for one section** when it has both a behaviour op and a correction op. One card, labelled ops.
8. **A silent zero.** The diff read fails, no card opens, and nothing says why — it looks like "nothing changed".
   VD9's brief line and summary line must appear.

---

## Constitutional Alignment — contradiction check (2026-10-04)

| Decision | ADR touched | How |
|---|---|---|
| VD1, VD3 | ADR 0235 §4, 0251 §3 | amended by ADR 0253 |
| VD2 | ADR 0252 §7, ADR 0227 | the build record is read as a report; a person still signs |
| VD4 | ADR 0035, 0039, 0237 §1 | card only; signature required; nothing blocks |
| VD5–VD7 | ADR 0253 §5 | one migration; metadata only |

Guardrails: K7, K8, N2, N17.
