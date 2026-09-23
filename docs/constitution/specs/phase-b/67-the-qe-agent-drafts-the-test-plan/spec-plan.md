# Spec Plan: The QE agent — the test plan is drafted by an agent that reasons about tests, not by a regex

**Status:** `built` · 2026-09-23 · unit U17 · tests 689 passed, 12 skipped (unchanged; tree baseline, see the implementation log) · both grouped sessions (A: `tasks/01`; B: `tasks/02`) done in one sitting — [ADR 0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) (the QE agent, its call site, the recycle consequence) · [ADR 0201](../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) (the failure contract, the auto-coverage amendment)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U17 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context`
**Depends on:** U15 (phase-b/65, built — the Feature Brief is an input and the append target) · U16 (phase-b/66, built — the routing table gains its parked row here)
**Governing ADRs:** [0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) · [0201](../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md). Also binding: [0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 · [0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4 · [0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §2 · [0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) · [0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §4 · [0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) (amended by 0201) · [0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) · [0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) · [0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) · [0183](../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md) §3 · [0188](../../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) §3 · [0194](../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)–[0199](../../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md) · [0118](../../../../decisions/0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md) · [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)

> **Amended 2026-09-24 (pointer only; this Status describes what was built on 2026-09-23 and claims nothing further):** VD12 is amended by [ADR 0204](../../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) for Claude Code sessions only — the hosted QE job still only records. The QE call site moves out of `cmd_build` into a hosted job by [ADR 0202](../../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md). The U17 review findings F1–F7 are fixed by unit U18, [spec phase-b/68](../68-the-test-plan-is-drafted-where-the-build-is-reported/spec-plan.md) (not yet built).

## Start here (Mode B sessions)

| Session | Task files | Reads first |
|---|---|---|
| **A** | [`tasks/01-the-qe-agent-and-the-drafting-call.md`](tasks/01-the-qe-agent-and-the-drafting-call.md) | ADR 0200 in full; ADR 0201 §1; the ⚠️ block's settle-first list |
| **B** | [`tasks/02-the-hitl-half-routing-refusal-and-card.md`](tasks/02-the-hitl-half-routing-refusal-and-card.md) | ADR 0201 §2; ADR 0197 §5 (`GATE_QUESTION_ROUTING`); ADR 0113 §4 |

Each task's Evaluation Criteria are verified in full before the next starts (CLAUDE.md §2). **No
migration anywhere in this spec.** No new packet type, no new approval type, no new route family.

## Problem

Every persona gate is supposed to be owned by the agent that produces its artifact. One gate breaks
that claim: the `test_plan` packet declares `producer_persona_or_agent="qa_test_owner"`
(`agent_monitoring/packet_types.py:121`), but its `cases` are derived by a **regex over the added
lines of the diff** (`agent_core/cli/plan_build.py:77`, called from `cmd_build`'s self-check block
:901–950). No model call touches it. The `test_coverage` gate — the `qa_test_owner`'s sign-off —
asks a human to sign a test plan no agent ever reasoned about, and because `qa_test_owner` is a
covered-auto persona ([ADR 0053](../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)),
an auto-delegated job can approve a regex-derived plan. Nobody — agent or human — ever thought
about the tests.

The owner's requirement: **the agents own their artifacts.** The owner decided before this session
opened: **it is a new, seventh QE agent** ([ADR 0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)
§1 — the vision catalog names no QA/testing agent to build toward; the name is new and the persona
vocabulary stays `qa_test_owner`).

## Existing System Fit

- **The packet envelope is frozen at six types** ([ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3) — the QE agent produces the *existing* `test_plan` type; the `cases` shape contract is kept, only the derivation changes. `optional_fields` widens by the ADR 0114 payload-key precedent (`plain_summary` joins `coverage_notes`).
- **The call site is existing** — Feature Build's self-check block in `cmd_build` (`plan_build.py:901–950`), behind the same `qa_ratified and result.patch` conditions, the same skip-if-exists guard, the same `_recycle_argv` stash. `producer_call_site` is unchanged.
- **The append mechanism is existing** — `db.append_dossier_feature_brief` (U15/ADR 0195), called in the same worker the drafting call runs in. The gate-question mechanism is existing (U16/ADR 0197) — this spec adds the one routing row phase-b/66 parked.
- **The evidence join is existing** — `_test_coverage_build_evidence` (`_helpers.py:4169`) carries the build's test-run evidence; untouched.
- **The registry is existing** — `agent_core/agents/registry.py` walks the directory; a new module self-registers.

## Functional behavior

On a build whose dossier ratifies `qa_test_owner`, after the patch is produced the build worker
makes **one class-D model call** — the QE agent, reading the admitted feature spec payload, the
diff, the Feature Brief and a deterministic listing of the repo's existing test layout — and writes
one draft `test_plan` packet (`producer="agent"`, `produced_by="qe"`): `cases` each naming the spec
section it tests, `coverage_notes` with real content (covered / deliberately not / what the signer
should look at), `plain_summary`. The same call appends one entry to the dossier's Feature Brief.
If the call fails: no packet, a visible `test_plan_error` marker on the run, the PR body and the
gate card — and the merge gate still refuses an unsigned plan, as it does today. At resolution:
an auto-delegated job refuses the `test_coverage` gate whose draft was QE-produced; a human
`qa_test_owner` (or admin substitute) signs, and the card shows the packet, the build evidence and
the composed log, identically for every viewer.

## Decisions Required

All rows closed 2026-09-23 — none may be re-opened by a build session.

| # | Decision | State |
|---|---|---|
| 1 | ~~What "the QA agent" is: a seventh agent vs extending Feature Planning / Product Understanding~~ | closed — the owner decided before the session opened: **a new, seventh QE agent** ([ADR 0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) §1, with the justification against the six-agent closed loop and the vision-catalog reconciliation; extensions and a standalone QA pass are the named rejected alternatives) |
| 2 | ~~What the agent produces; which inputs; `plain_summary` or not~~ | closed — [ADR 0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) §2 (one class-D call over spec payload + diff + Feature Brief + a deterministic test-layout listing, token cost named; real `coverage_notes`; **`plain_summary` added** per the ADR 0114 payload-key precedent, whose §2 row is amended by name; the `cases` shape contract kept) |
| 3 | ~~When and where it runs; the recycle consequence~~ | closed — [ADR 0200](../../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md) §3 (at Feature Build's self-check, replacing the regex at the same call site; `producer_call_site` unchanged; the recycle re-run target is the QE drafting step by construction — the `_recycle_argv` stash is unchanged, decided deliberately) |
| 4 | ~~Fail-open vs fail-closed on a failed derivation~~ | closed — the owner chose **fail-open with a visible marker** ([ADR 0201](../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) §1: no packet + `test_plan_error` on the run/PR/card, ADR 0183 §3's shape; VD9's merge-gate refusal is the unconditional backstop; **the regex is deleted — a silent fallback is the named wrong answer**; ADR 0188 §3's owed-evidence pattern considered and rejected) |
| 5 | ~~May an auto-delegated job approve an agent-drafted test plan~~ | closed — the owner chose **the human, always** ([ADR 0201](../../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md) §2: `cmd_auto_persona_decision` refuses a QE-produced draft at resolution time, ADR 0053 amended by name — the second such amendment, after ADR 0198 §3; machine-agrees-with-machine is the pattern the HITL model exists to prevent) |
| 6 | ~~The brief join: one append or a second ledger~~ | closed — carried by [ADR 0195](../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §1's same-call contract, which this unit's producing call finally satisfies (the open row phase-b/65 parked for this spec); one append through `db.append_dossier_feature_brief`, never a second ledger ([ADR 0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)) |
| 7 | ~~What the `test_coverage` card renders~~ | closed — carried by [ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §4: the packet contents (cases, coverage notes, plain summary) + the build evidence it already carries + the composed "what happened so far" log (U15), one card for every viewer; rendering never changes what is signed; the ADR 0201 marker renders when a draft failed |
| 8 | ~~The audit of the remaining artifacts: does every gate's artifact have an agent behind it~~ | closed — **Verified Decision VD10 below** (the walk of ADR 0114's producer table plus the deterministic appends; gaps named, none built here) |

## Verified Decisions

Implementation-shape answers, closed from repo evidence and the owner's rulings — restated so no
task re-derives them:

1. **Names and vocabulary.** Agent module `agent_core/agents/qa_engineering.py`, class `QeAgent`
   (roster naming style); prompt directory `agent_core/prompts/test_plan/`; the **persona stays
   `qa_test_owner`** everywhere (gates, routing tables, roster, stored data — no rename migration).
   The packet's `produced_by` value is `"qe"`.
2. **One call, one class.** The drafting call is class-D ([ADR 0118](../../../../decisions/0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md)
   — a weaker model is acceptable where a human ratifies, and the human always ratifies here). It
   runs runtime-side in the build job (ADR 0015), never in an API route.
3. **The case contract.** Every drafted case names the spec section or acceptance criterion it
   tests. A case that cannot name what it tests is a regex in disguise and fails review.
4. **Drafting-only scope** (the owner's ruling). The QE agent never executes tests, never proposes
   executable commands; test-run evidence stays with the build's own self-check via
   `_test_coverage_build_evidence`. The gate's owner chain is unchanged (ADR 0151 §1).
5. **Recycle unchanged in machinery.** `_recycle_action: "build"` / `_recycle_argv` are stashed
   exactly as today; the replay re-runs the build, which re-runs the QE draft. The recycle reason
   reaches the QE agent through the task-file text, as build reasons do.
6. **The routing row.** `GATE_QUESTION_ROUTING` gains the row phase-b/66 parked: the QE producer's
   stage maps `test_adequacy` → `qa_test_owner` (one row in one module — ADR 0197's mechanism is
   unchanged, and no other producer's rows are pre-written).
7. **Level-1 is untouched** (ADR 0094 — LLM-free), the admission boundary is untouched (draft at
   the self-check, admit only at the merge gate, ADR 0103 §4 VD8/VD9), and no packet type, approval
   type, route family, or migration is added anywhere in this spec.
8. **The regex is deleted, never a branch.** `_derive_test_cases_from_patch` and its filler case
   are removed in session A. No task file offers a fallback branch; ADR 0201 §1 names the silent
   fallback as the wrong answer.
9. **The map and docs reconcile set moves with the build:** `map/03`'s R4 rows 7a/7b (the draft
   step's producer and the failure marker), `map/01`'s agent row (a seventh member), `map/05`'s
   `test_coverage` card surface, `docs/architecture/blocks/` (a QE row), and the
   `docs/product/hitl-decision-model.md` row only if the build adds a HITL row (it should not —
   VD4's owner chain is unchanged).
10. **The decision-8 audit — every gate's artifact now has an agent or an honest deterministic
    reason behind it.** Walked against ADR 0114 §2's producer table and the current code
    (2026-09-23):

    | Artifact / append | Produced by | Verdict |
    |---|---|---|
    | `feature_spec` payload | Feature Planning, one class-A call, `plain_summary` in the same call | ✅ agent |
    | `test_plan` payload | the QE agent (this spec — was the regex, the one gap) | ✅ agent after session A |
    | `deployment_view` payload | the deterministic read-only inventory (`infra.py`), narrated by the class-B call that already runs in the same command | ✅ honest deterministic reason (ADR 0114 §2 — the inventory is a measurement, not a judgment; the prose is stored on `audit_reports.narrative`) |
    | `feature_intent` (ticket path) | drafted from the ADO ticket by `cmd_plan --from-ticket` — deterministic field copy, no model call | ⚠️ named gap, **not built here**: the ticket's own text is the customer's artifact and the level-2 session re-plans it through Feature Planning; recorded honestly rather than papered over with a call |
    | The Feature Brief | drafted by the persona pass's own call (ADR 0194), appended by each producing call | ✅ agent |
    | Resolve-time appends (learnings, gate-question entries, heading, sequence) | deterministic code by design (ADR 0114's economy rule — no reasoning is missing from a log line) | ✅ honest deterministic reason |

    **Outcome: no remaining gate asks a human to sign an artifact no agent reasoned about.** The
    one ⚠️ row is a gap in name only — the customer's ticket is the customer's artifact, and the
    planning loop re-reasons it downstream. Nothing beyond this spec's scope is built for it.
11. **How the `test_plan_error` marker reaches an already-open PR** (owner ruling, this
    implementation session, 2026-09-23): the PR body is rewritten, best-effort — a `gh pr view` /
    `gh pr edit --body` call through `agent_core/integrations/github_pr.py` adds a
    `Test plan NOT drafted: …` line; a failed rewrite is logged only, never fatal, never blocks the
    build's own exit code.
12. **What happens to a QE-tagged `[qa_test_owner|test_adequacy]` question** (owner ruling, this
    implementation session, 2026-09-23): it is **recorded, not gated** — folded into the Feature
    Brief entry the drafting call appends and into the packet's own `coverage_notes`; the
    `GATE_QUESTION_ROUTING["build"]` row (VD6) exists only to admit the tag vocabulary on that
    recorded question, never to open a `planning_question` gate for it. No task file may add a
    `build`-stage gate-opening path on the strength of this row.

## Scope boundary — not in this spec

- Any change to `test_plan`'s admission boundary or the merge gate order (ADR 0103 §4).
- Any new packet type; any change to the six original agents' artifacts beyond VD10's audit record.
- Any QE execution surface — the agent drafts; it never runs anything (VD4).
- Frontend work beyond what decision 7 forces — the SPA slice is the `test_coverage` card render only.
- A HITL-doc row or persona-slot change for the QE agent — it opens no gate of its own (ADR 0200 §1).

## Review Notes

*(written at Mode A close — read before implementing)*

1. **The skip-if-exists guard and the recycle path interact.** A recycle writes a superseding
   version even when a `test_plan` exists for the subject; the non-recycle path skips when one
   exists. Both behaviours are today's — do not "fix" the apparent asymmetry (phase-d/22 `tasks/03`
   decided it deliberately).
2. **`test_plan_error` and `self_check_error` are siblings, not one field.** The self-check can
   fail while the QE draft succeeds and vice versa; merging them into one error string loses which
   pass failed. The PR body and the card must be able to say each separately.
3. **The marker renders on a card that may not exist yet.** When the draft fails, no packet waits
   and the merge gate never opens — so the card that surfaces the marker is the *dossier's* §10
   state / build-evidence view, not the unopened gate. Check where the human actually looks before
   rendering (VD9 + map/05).
4. **Auto refusal keys on the packet's producer identity.** Existing regex-era drafts (if any
   survived in a database) predate `produced_by="qe"` — the refusal keys on what is stored; do not
   invent a backfill migration (VD7: no migration anywhere in this spec).
5. **The routing row's stage key must match where the QE agent actually asks.** The routing table
   is keyed by producing stage (phase-b/66 VD2), not by approval type — read `GATE_QUESTION_ROUTING`'s
   existing rows before adding this one; a row keyed by the wrong stage 422s every question.
