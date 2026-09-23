# Spec Plan: The gate question, generalised — any gate's producing agent can ask the right persona, routed by kind, through the existing card

**Status:** `built` · 2026-09-23 · unit U16 · tests 689 passed, 12 skipped · both grouped sessions done — tasks/01+02 (backend: routing table, replay/refusal, brief join) then tasks/03 (SPA: `isPlanningQuestion` → data-driven `hasQuestionThread`, per-stage headline lookup); no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U16 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` → `frontend-ux`
**Depends on:** U15 (phase-b/65, built) — its brief append is the integration point, used, never duplicated · D16 (phase-d/25, built) — the mechanism widened, never superseded
**Governing ADRs:** [0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) (widen in place, the routing table, kind tags, one vocabulary home) · [0198](../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) (replay/refusal contract, the brief join, auto coverage) · [0199](../../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md) (purposeful questions framed in the feature's own record) · binding unchanged: [0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) · [0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1 · [0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) · [0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) §2 · [0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) §3 · [0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §4 · [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) · [0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1/§2 · [0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 · [0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) §3 · [0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 · [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) · [0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)

> **Amended 2026-09-24 (pointer only; what was built is unchanged):** Decision 6's "no new modal" clause is superseded by [ADR 0205](../../../../decisions/0205-a-question-reaches-its-person-as-a-focused-dialog-that-opens-on-their-next-visit-one-question-at-a-time.md) — a question now also opens as a focused dialog on its person's next visit. That dialog is built by unit U19, [spec phase-b/69](../69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md), not here.

## Problem

A routed clarifying question exists (`planning_question`, unit D16, [ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)) and works — but only Feature Planning can ask, only during planning rounds, and only to `{product_manager, domain_expert}` (`feature_planning.py::QUESTION_PERSONA_VOCABULARY:160`). The QA owner at `test_coverage`, UX at `ux_intent`, the PM at level-1 — no persona at any other gate can *be asked* a question the producing agent genuinely needs answered; the agent must guess or block.

The owner's requirement: any gate's producing agent (the existing six-agent roster — no new agents) may ask the right persona a question with options, routed so a technical question can never land on a non-technical persona and a business question never on QE, through the same approval-card question-thread UI that already exists. **No second mechanism.**

Owner rulings recorded 2026-09-23 (this session): *every persona will have their types of questions — no generalisation* (each persona is askable only for their own domain's question kinds); *per-question kind tag, machine-enforced*; *widen in place, no rename, no migration*.

## Existing System Fit

Everything needed exists; nothing here creates a new mechanism:

- **The gate, its verbs and its card** — `planning_question` (D16): one approval per persona, the thread UI, approve-requires-answers (422), reject-reason-is-answer, hold, kill, recycle-refused (422).
- **The one open site** — `plan_submissions.py::_open_planning_question_gates` (:53–111): grouping, assignment fallback chain, round numbers, duplicate linking.
- **The resolve + drain** — `_helpers.py::_approve_planning_question` (:4767) / `_maybe_resume_planning` (:4962): answers on `patch_data`, last-pending-question drain, stashed-argv replay, the R19 local-`--repo-path` refusal, sibling-run answer sharing.
- **The brief append** — `db.append_dossier_feature_brief` + the resolve-time deterministic record ([ADR 0195](../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)): the integration point; a question's resolution feeds the brief through this same mechanism, never a parallel ledger.
- **The roster's one home** — `agent_monitoring/personas.py::PERSONAS` (`personas.md`'s founding rule); the routing table lands next to it.
- **The transcription discipline** — `SECTION_ACCOUNTABLE_PERSONA` is transcribed and validated, never chosen; the routing table's import-time invariants copy it.

## Functional Behavior

1. **The producer tags kind with persona** — `- [persona|kind] question` (e.g. `- [product_manager|product_intent] Should checkout support guest mode?`). Options (2–4, at most one `(recommended)`, never preselected) unchanged ([ADR 0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) §2).
2. **Parse-time degradation for model slips** — out-of-vocabulary persona or kind: the question is kept, its persona/kind unset, warning logged (ADR 0108 VD3's discipline). A kind with an unset persona falls back through the *kind's owners'* claims, then unassigned → org-admin substitute; kind-less questions keep today's full fallback chain.
3. **Open-time 422 for wiring bugs** — an in-vocabulary `(stage, persona, kind)` triple not admitted by the stage's routing row raises 422; no gate opens; the run surfaces the refusal like any other `submit_plan` failure. Never a silent mis-route.
4. **Import-time invariants fail loudly** — a bad routing row (unknown persona/kind, cross-domain kinds, QE with a business kind, technical kind on a non-technical persona) crashes the module at import.
5. **Resolution** — unchanged verbs; the resolution appends the Q&A (stage, persona, round, question, answer, verb, `resolved_by`) to the Feature Brief deterministically; a producer with a stashed replay drains and re-enqueues when the last pending question on the run resolves; a producer without one stashes nothing and no job is enqueued; the R19 refusal stands.
6. **Auto coverage refuses a persona with a pending gate question** on the dossier — visibly, at resolution time ([ADR 0198](../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) §3).
7. **The card** — the thread renders for any approval carrying `questions` in `patch_data` (data-driven, not type-keyed); per-stage headline copy; one card for every viewer ([ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §4).

## Data Changes

**No migration.** The question payload gains a `stage` key (absent = `plan`, the only producer today — no backfill) and per-question `kind` (parsed from the tag). Nothing else moves.

## API Contract

No new route family (K3 untriggered). The existing approve payload's `answers` list is unchanged — answers stay positional against the questions. A 422 at question-open time surfaces through the existing submit-failure path.

## Risks

- **Tag-format regression in the producer's parse:** the `[persona|kind]` tag must degrade, never drop, a question when the model mangles it — mitigated by keeping ADR 0108 VD3's degradation branch as the only parse failure mode.
- **422 stranding a run:** a wiring-bug 422 leaves the run `pending_clarification` with the refusal printed — loud by design; the fix is a one-line routing-row edit, in one module.
- **Brief append volume:** one append per question resolution — bounded by the question count (D16 asks 2–3); no pagination question arises at this scale.

## Implementation Plan — two grouped sessions (no migration)

| Session | Tasks | Stops when |
|---|---|---|
| **A** (`agent-context`) | `tasks/01` (the routing table + kinds in `personas.py`, import-time invariants, the producer prompt + parser kind tag) → `tasks/02` (open-time 422 + `stage` key + dedup identity, resolution brief append, auto-coverage refusal, the narrowed stash guard) | Each task's Evaluation Criteria verified in full before the next starts |
| **B** (`agent-context` → `frontend-ux`) | `tasks/03` (the SPA: data-driven thread flag, per-stage copy) | Same; verified with `npx tsc -b` + `npm run build` + a real-browser walkthrough |

## Constitutional Alignment

- **N17 honored** — this session wrote ADRs, this plan and task files; no code.
- **ADR 0108 preserved, not superseded** — every § of it still holds; 0197/0198 widen the routing, the identity and the resolution contract only.
- **ADR 0151 §1** — one owner per gate: the question's tagged persona through the existing resolution chain; the requester still may not resolve their own request (ADR 0104 §5).
- **ADR 0094/0015** — level-1 stays LLM-free (no routing row, open attempts 422 by absence); the hosted app never executes; replays refuse local-path stashes.
- **ADR 0099 §3** — no seventh packet type; questions are approvals.
- **ADR 0195/0066** — one authored source per fact: the brief is written through, never duplicated.
- **ADR 0113/0037** — one card for every viewer; no persona-keyed rendering.
- **A7/K7/K8** — store-function changes land in `db.py` + both backends together if any are needed (none are planned); no new tests unless asked; no commit unless asked.

## Decisions Required Before Implementation

All closed 2026-09-23 — from the bound ADRs, repo evidence, and the owner's three rulings of
this date. Struck through — **never re-opened, never taken as a fork**:

| # | Decision | State |
|---|---|---|
| 1 | ~~Evolution vs. new type: widen `planning_question` in place vs. rename to `gate_question` vs. a second approval type~~ | closed — [ADR 0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §1 (widen in place; the stored type string stays; **no migration** — pending rows drain through unchanged code; rename rejected as pure churn) |
| 2 | ~~The per-gate persona routing table~~ | closed — [ADR 0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §2 (stage → persona → kinds; each persona only their own kinds — the owner's ruling; seven kinds mapped one-to-one to owned domains; import-time invariants; one live row — the planning stages — plus reserved rows landing with their producer specs; absence refuses 422) |
| 3 | ~~Which producers may open a question, where, and at which moment~~ | closed — [ADR 0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §2's inventory (only Feature Planning has a hook point today — the `needs_clarification` branch; every other stage recorded as *no hook point*, not fixed here; **the QA agent is Session 3's finding** — open row below) |
| 4 | ~~Replay semantics per producer~~ | closed — [ADR 0198](../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) §1/§2 (stash → drain-and-replay on last resolve, R19 refusal verbatim; no stash → the answer appends to the brief and the gate resolves, no job) |
| 5 | ~~Question identity & dedup~~ | closed — [ADR 0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §4 (stage + persona + normalized text; owned by the one open-time helper; conservative full-group match, ADR 0177 §3 mechanics unchanged) |
| 6 | ~~UI: does the card thread generalise unchanged~~ | closed — [ADR 0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §6 (yes; the two type-keyed branches become data-driven; per-stage copy; one card for every viewer; no new modal — nothing the card cannot express) |
| 7 | ~~Vocabulary enforcement: where the single home is~~ | closed — [ADR 0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) §5 (`GATE_QUESTION_ROUTING` in `agent_monitoring/personas.py`; the parser and prompt both read/render from it — ADR 0106; `QUESTION_PERSONA_VOCABULARY` dies as an independent constant) |
| 8 | ~~Auto coverage and pending questions~~ | closed — [ADR 0198](../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) §3 (a persona with a pending gate question is **not** auto-resolvable; refusal at resolution time, visible; ADR 0053's reach amended by name) |
| 9 | ~~The brief join: same mechanism or parallel ledger~~ | closed — [ADR 0198](../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) §2 (the SAME `append_dossier_feature_brief` resolve-time mechanism Session 1 built; composed from the resolution's own strings; never a parallel ledger — ADR 0066) |
| 10 | ~~Framing & purpose: what context frames a question, and when is a question legitimate at all~~ | closed — [ADR 0199](../../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md) (the owner's ruling: questions are framed in the feature's own accumulated record — the digest every producer already reads: prior answers, `dossier_learnings`, the brief + composed log in the bundle; and asked only when the answer changes what the gate produces — settled? inferable? purposeful? — prompt discipline backed by the structural guards already built; no purpose classifier, no purpose field) |

**One open row, by instruction:** the `test_coverage` routing row and its producer hook wait on
Session 3's QA agent spec (`test_plan` today is a regex, `plan_build.py:75`). The mechanism
lands without it; Session 3's spec adds the row — a one-line edit in one module.

## Verified Decisions

Implementation-shape answers, closed from repo evidence and the owner's rulings — restated so no
task re-derives them:

1. **The stored type value stays `planning_question`.** "Gate question" is the concept name in
   prose, docs and card copy only. The stash keys (`planning_replay_action`/`planning_replay_argv`)
   keep their names. No migration; no backfill of any stored row.
2. **The routing table's key is the producing stage, not the resolved approval type** — the §03
   `feature_spec` gate no longer opens while its producer asks happily. Live rows: `plan` and
   `level-2` (identical, both Feature Planning). Reserved rows are **not** pre-written; absence
   refuses 422 loudly, and a row lands with the spec that names its producer.
3. **The kind vocabulary is seven kinds**, each owned by the persona(s) whose domain it is:
   `product_intent`→`product_manager`, `business_rule`→`domain_expert`, `scope_priority`→
   `business_stakeholder`, `technical`→{`tech_lead`,`architect`}, `test_adequacy`→
   `qa_test_owner`, `ux`→`ux_designer`, `security_constraint`→`security_compliance`.
   `TECHNICAL_KINDS` is derived (never hand-copied) as the kinds whose owners are all in
   `TECHNICAL_PERSONAS`.
4. **The tag format is `[persona|kind]`**, one tag per question. Parse-time degradation
   (out-of-vocabulary → keep, unset, warn) is the only parse failure mode; open-time 422 is
   reserved for in-vocabulary triples the routing row does not admit. The narrowed fallback
   (kind's owners' claims → unassigned → admin substitute) applies only when a kind survived
   and a persona did not.
5. **The brief append fires at every gate-question resolution** — including producers that also
   replay (the resolution append records the human's answer; the replay's landing append records
   what the re-drafted plan decided; one store, one writer each, `submit_plan`'s existing round
   entry untouched).
6. **The auto-coverage refusal is checked in `cmd_auto_persona_decision` at resolution time**
   (a question can open after the enqueue); the enqueue site may also skip as an optimization;
   the refusal is visible on the job output, and the gate stays pending for a human.
7. **The SPA changes are exactly two branches made data-driven** — `Approvals.tsx`'s
   `isPlanningQuestion` (keyed on `patch_data.questions` presence) and `copy.ts`'s headline
   (per-stage variants keyed on the payload's `stage`, defaulting to today's planning copy) —
   plus nothing else: verbs, thread, option chips, the disabled-approve hint and one-card-
   for-every-viewer are untouched.
8. **Test close-out — no new committed tests (K7).** Backend tasks verify with scratch scripts
   against real module imports and the real open/resolve helpers (verification scripts, deleted
   after); the SPA task verifies with `npx tsc -b`, `npm run build` exit 0 and a real-browser
   walkthrough of a question card. `uv run pytest` runs once at each session's end and records
   the before/after count in the implementation log (the phase-b/58–61 precedent).
9. **The purpose rule is prompt discipline + structural guards, no new machinery** ([ADR 0199](../../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)):
   the rendered prompt rules gain the three tests (settled? inferable? purposeful?) and the
   framing instruction — the framing context is the runtime bundle's dossier half every
   dossier-bound producer already reads (prior answers, `dossier_learnings`, the brief + its
   composed log), so **no new context mechanism, no purpose field on the payload, no
   purpose-classifier model call at open time**. The structural guards each already catch one
   asking-for-the-sake-of-it path: dedup (never re-asks an identical open question), ADR 0177 §3
   pre-seeding (every replay carries the answers of record), the resolution brief appends (the
   next producer reads what was answered), and ADR 0108 §4 (a producing run that needs nothing
   opens nothing).

## Start here (Mode B — sessions A then B)

| Task | Session | Stream | Summary |
|---|---|---|---|
| [tasks/01](tasks/01-the-routing-table-and-the-kind-tag.md) | A | `agent-context` | `GATE_QUESTION_ROUTING` + kinds + import-time invariants in `personas.py`; the producer prompt's `[persona|kind]` tag + parser, rendered from the module |
| [tasks/02](tasks/02-open-time-enforcement-resolution-and-auto-refusal.md) | A | `agent-context` | Open-time 422 + `stage` key + dedup identity; the resolution brief append; the auto-coverage refusal; the narrowed stash guard |
| [tasks/03](tasks/03-the-card-thread-becomes-data-driven.md) | B | `frontend-ux` | The SPA: data-driven thread flag, per-stage headline copy |
