# Evidence — request 01 (open dossier)

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.

**Gathered:** 2026-09-24 · **By:** evidence worker (session on request 01)

## KNOWN

- A dossier's five section states live in `dossiers.sections_json` as one JSON column (migration:
  `agent_monitoring/migrations/versions/0007_dossier_persona_gates.py:14,43`; write:
  `agent_monitoring/db_sqlite.py:1887-1889` `update_dossier_sections`, same function mirrored for
  Postgres at `agent_monitoring/db_postgres.py:1846-1849`).
- The SPA's dossier page renders exactly five fixed section cards — §01, §03, §12, §11, §10 —
  from the constant `SECTIONS` (`agent_monitoring/frontend/src/pages/Dossier.tsx:155-170`).
- `agent-cli open-dossier` is the intake writer: it marks §01/§03/§12 `pending_review`
  (`agent_core/cli/dossier.py:114-117`) through `persist_state` → `update_dossier_sections`
  (`agent_core/cli/dossier.py:49-54`).
- The Feature Brief is drafted during that same open-dossier run and stored via
  `set_dossier_feature_brief` with `version: 1`, `meaning`, `touches`, `decisions_needed`,
  `sources`, empty `appends` (`agent_core/cli/dossier.py:372-386`).
- Four writers append to the brief's `appends[]` via `append_dossier_feature_brief`:
  plan submission (`agent_monitoring/plan_submissions.py:403-420`), gate-question resolution
  (`agent_monitoring/api/_helpers.py:4845-4866`), the hosted QE draft job
  (`agent_core/cli/qe_draft.py:183-195`), and level-1 approval
  (`agent_monitoring/api/_helpers.py:4610-4615`). Every writer is best-effort/fail-open
  (`agent_monitoring/plan_submissions.py:421-422`, `agent_monitoring/api/_helpers.py:4867-4868`).
- Section statuses also flip on approval events without a CLI run: level-1 approval flips §03 to
  `ratified` (`agent_monitoring/api/_helpers.py:4618-4627`), other gate approvals flip their
  mapped section (`agent_monitoring/api/_helpers.py:4023-4028`), level-1 marks non-ratified
  conditional sections `not_required` (`agent_monitoring/api/_helpers.py:4297-4305`), and a
  direct-ratify POST flips §11/§12 (`agent_monitoring/api/_app.py:5192-5220`).
- The GET-dossier response composes the page's text read-time: `section_artifacts` — §12/§11 and
  §01 carry the product's stored baseline text merged at read, §03 a packet, §10 build evidence
  plus the drafted `test_plan` (`agent_monitoring/api/_helpers.py:1946-1960`) — plus
  `feature_brief` (`agent_monitoring/api/_app.py:4550`), `feature_brief_log` composed from the
  brief's appends, the learning ledger and resolved gate decisions
  (`agent_monitoring/api/_app.py:4552-4554`), and the `learnings` ledger rows
  (`agent_monitoring/api/_app.py:4527-4534`).
- The brief renders on the page as the `meaning` paragraph, `decisions_needed` list and sources
  (`agent_monitoring/frontend/src/pages/Dossier.tsx:401-424`) with the composed log beneath it
  (`agent_monitoring/frontend/src/pages/Dossier.tsx:728-736`).
- Gate resolutions write the append-only `dossier_learnings` ledger deterministically, server-side,
  no LLM in the write path (`agent_monitoring/api/_helpers.py:5542,5547`).
- The open dossier page polls its GET every 3 seconds while `status === "open"`
  (`agent_monitoring/frontend/src/pages/Dossier.tsx:2100-2108`).
- Spec phase-b/71 records that the §11 risks card today shows nothing and renders the empty text
  "Nothing is drafted for this section yet — an org admin re-runs understanding on Product", and
  that this instruction is wrong because §11 is derived product-scoped from mirrored incidents
  (`docs/constitution/specs/phase-b/71-a-features-risks-are-filled-in-as-its-spec-develops/spec-plan.md:23-27`);
  the SPA still renders that sentence
  (`agent_monitoring/frontend/src/pages/Dossier.tsx:756-760`).
- §11's per-dossier derivation was deleted: it "was, until gap G4b, derived once per dossier open
  from that PR's Change Impact" and "§10's dossier derivation is deleted outright"
  (`agent_core/agents/product_import.py:967-971`); the product-scoped §11 derives from mirrored
  incidents (`agent_core/baseline_deriver.py:304-306`).
- ADR 0189 as built (spec phase-b/60) states: "Nothing re-invokes a drafter for a dossier's own
  section text — ADR 0176 stands (owner, 2026-09-21)"
  (`docs/constitution/specs/phase-b/60-the-dossier-learns/spec-plan.md:63-64`).
- The request's own files record that none of specs 69–71 delivers the scenario's core, the dossier
  text moving on its own (`request.md:26-28`), and the scenario wording is statement #12
  (`statements.md:22`).

## UNKNOWN

- Whether any code path updates a dossier's text on a timer, schedule or inbound webhook without an
  approval resolve, plan submission, or hosted-job event: the writer inventory above came from
  grepping all callers of `update_dossier_sections`, `set_dossier_feature_brief`,
  `append_dossier_feature_brief` and `create_dossier_learning` across `agent_core/`,
  `agent_monitoring/` and `scripts/`; none of the found callers is timer- or webhook-triggered.
  What the dossier's text *should* do next is not a fact the repo can answer — that is the owner's.

## CONFLICTING

- The §11 card's rendered empty text tells the reader an org admin re-runs understanding on Product
  (`agent_monitoring/frontend/src/pages/Dossier.tsx:756-760`), while spec phase-b/71's problem
  section says that instruction is wrong — §11 derives from mirrored incidents whenever a repo is
  read, and re-running understanding does not produce it
  (`docs/constitution/specs/phase-b/71-a-features-risks-are-filled-in-as-its-spec-develops/spec-plan.md:23-27`).
- Statement #12's scenario asks for text updating "as the work moves, without re-running anything"
  (`statements.md:22`, `request.md:13`), while the built spec phase-b/60 records the owner's
  2026-09-21 ruling "Nothing re-invokes a drafter for a dossier's own section text — ADR 0176
  stands" (`docs/constitution/specs/phase-b/60-the-dossier-learns/spec-plan.md:63-64`). Both are
  recorded owner words with dates; not resolved here.

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.

- [x] answered 2026-09-24 — Which dossier sections show text today, and what writes each one (`path:line` of the writer and of the render)?
  - KNOWN: five section cards render, from `SECTIONS` (`agent_monitoring/frontend/src/pages/Dossier.tsx:155-170`). Text per card:
    - §01 (Scope): request text + the product's stored baseline §01 merged at read
      (`agent_monitoring/api/_helpers.py:1953-1960` `_merge_baseline_fields`, called with
      `{"source": "request"}`); written by the baseline pipeline into the product's stored baseline
      sections (`agent_monitoring/api/_helpers.py:1919-1921` names the shared baseline read).
      Rendered by `BaselineArtifact` (`agent_monitoring/frontend/src/pages/Dossier.tsx:753-760`).
    - §03 (Spec): the latest `feature_spec` packet on the dossier
      (`agent_monitoring/frontend/src/pages/Dossier.tsx:613-615,738`); packet written by
      plan-submission upload (`agent_monitoring/plan_submissions.py:403-411` writes both packet and
      brief append).
    - §12 (Baseline): product's stored baseline §12 text
      (`agent_monitoring/api/_helpers.py:1956-1957`); render
      `agent_monitoring/frontend/src/pages/Dossier.tsx:640-641,753-760`.
    - §11 (Risks): product's stored baseline §11 text, same merge
      (`agent_monitoring/api/_helpers.py:1956-1957`); when absent, the empty sentence renders
      (`agent_monitoring/frontend/src/pages/Dossier.tsx:756-760`). Product §11 written by
      `agent_core/baseline_deriver.py` from mirrored incidents (`agent_core/baseline_deriver.py:304-306,364-366`).
    - §10 (Build): build evidence from the `test_coverage` gate's `patch_data`
      (`agent_monitoring/frontend/src/pages/Dossier.tsx:653,656-661`) plus the QE agent's drafted
      `test_plan` packet (`agent_monitoring/api/_helpers.py:1949-1952`); test-plan packet and brief
      append written by the hosted QE job (`agent_core/cli/qe_draft.py:171-195`).
  - KNOWN: beyond the five cards, the page renders the Feature Brief (writer
    `agent_core/cli/dossier.py:372-386`; appends at
    `agent_monitoring/plan_submissions.py:417`, `agent_monitoring/api/_helpers.py:4861-4866`,
    `agent_core/cli/qe_draft.py:183-195`, `agent_monitoring/api/_helpers.py:4610-4615`; render
    `agent_monitoring/frontend/src/pages/Dossier.tsx:401-424,728-736`), the learnings ledger
    (writer `agent_monitoring/api/_helpers.py:5542,5547`; composed into the response at
    `agent_monitoring/api/_app.py:4527-4534`), and `feature_brief_log` composed at read time
    (`agent_monitoring/api/_app.py:4552-4554`).

- [x] answered 2026-09-24 — Which of those sections change without anyone re-running a command, and on what event?
  - KNOWN: events that change dossier text with no CLI re-run, all HTTP- or job-triggered:
    - Level-1 approval resolved in the app: appends a deterministic brief entry
      (`agent_monitoring/api/_helpers.py:4610-4615`) and flips §03 to `ratified`
      (`agent_monitoring/api/_helpers.py:4618-4627`).
    - Any persona gate approval resolved in the app: flips its section to `ratified`
      (`agent_monitoring/api/_helpers.py:4023-4028`); §11/§12 flip on a direct-ratify POST
      (`agent_monitoring/api/_app.py:5192-5220`).
    - A gate question answered: appends the Q&A to the brief
      (`agent_monitoring/api/_helpers.py:4845-4866`).
    - Claude Code submitting a plan (HTTP POST, not a local command of the owner's): appends a
      brief entry and stores the `feature_spec` packet (`agent_monitoring/plan_submissions.py:403-420`).
    - A build's PR reported: the hosted QE job drafts the `test_plan` packet and appends the brief
      entry (`agent_core/cli/qe_draft.py:85-195`; the trigger is ADR 0202's hosted-job rule,
      `docs/decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md:54`).
  - KNOWN: the open dossier page re-fetches every 3 s while open
    (`agent_monitoring/frontend/src/pages/Dossier.tsx:2100-2108`), so any of those server-side
    changes appears on the page without the owner re-running anything — but every writer found is
    triggered by an HTTP action or a hosted job, not by time passing.
  - KNOWN: §11/§12/§01's baseline text changes only when the product's baseline sections are
    re-derived (`agent_core/baseline_deriver.py:304-306`); no dossier event re-drafts them.
  - UNKNOWN: any writer that updates dossier text with no approval, submission or job event — none
    found in the caller greps named under UNKNOWN above.

- [x] answered 2026-09-24 — Every place in specs phase-b/55–71 and ADRs 0194–0208 that describes the dossier's text changing over time: quote the line.
  - KNOWN (specs; quote + `path:line`):
    - "no accumulating 'what happened so far' across gates" (the problem) and "The Feature Brief
      closes this: one living, dossier-scoped context document at every human gate" —
      `docs/constitution/specs/phase-b/65-the-feature-brief/spec-plan.md:15-16`.
    - Title: "The dossier learns — one append-only learning ledger feeds the later cards, planning
      re-runs and the build" —
      `docs/constitution/specs/phase-b/60-the-dossier-learns/spec-plan.md:1`.
    - "Nothing re-invokes a drafter for a dossier's own section text — ADR 0176 stands (owner,
      2026-09-21)." — `docs/constitution/specs/phase-b/60-the-dossier-learns/spec-plan.md:63-64`.
    - "**The brief append** — `db.append_dossier_feature_brief` + the resolve-time deterministic
      record ([ADR 0195] §…): the integration point; a question's resolution feeds the brief
      through this same mechanism, never a parallel ledger." —
      `docs/constitution/specs/phase-b/66-the-gate-question-generalised/spec-plan.md:27`.
    - "one append through `db.append_dossier_feature_brief`, never a second ledger ([ADR 0066])" —
      `docs/constitution/specs/phase-b/67-the-qe-agent-drafts-the-test-plan/spec-plan.md:72`.
    - "A feature's Risks card (§11) shows nothing and tells the reader that 'an org admin re-runs
      understanding on Product'." and "risks start from incidents; if there are none, say so and say
      the section fills in as the spec develops" —
      `docs/constitution/specs/phase-b/71-a-features-risks-are-filled-in-as-its-spec-develops/spec-plan.md:23-27`.
    - "the living learned-context object (U12)" named as out of scope for spec 59 —
      `docs/constitution/specs/phase-b/59-the-close-story-is-recorded/spec-plan.md:58`.
  - KNOWN (ADRs; quote + `path:line`):
    - "a **Feature Brief** — a living, … later gate's producing agent appends to it." —
      `docs/decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md:47-53`.
    - "The owner's intent: every later gate's producing agent appends to the brief — what that gate
      …" — `docs/decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md:21`.
    - "signed, every append would stale every earlier signature, manufacturing the churn" (why the
      brief is never signed) —
      `docs/decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md:34`.
    - "The resolution appends the question and its answer to the dossier's **Feature Brief** —
      through the *same* append mechanism Session 1 built ([ADR 0195] …)" —
      `docs/decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md:58-60`.
    - "the dossier has accumulated a record — the clarifying answers of prior rounds, the
      `dossier_learnings` ledger ([ADR 0189] …), the Feature Brief and its composed 'what happened
      so far' log" —
      `docs/decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md:29-31`.
    - "The QE run appends to the Feature Brief in the same call (ADR 0195's same-call contract)" —
      `docs/decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md:183`.
    - "It calls `QeAgent.draft` once and writes the draft `test_plan` packet, the brief append, and
      any …" —
      `docs/decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md:54`.
    - "a producer that cannot re-run has its answer appended to the brief" (referenced decision
      text) —
      `docs/decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md:10,38,53`.
    - "**Risks found after the build** — the `risks` list in the hosted QE job's brief append." —
      `docs/decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md:32,49`.
