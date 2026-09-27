# 0218. A question for an earlier stage locks the live stage, a question for a later stage does not exist until that stage, and every question blocks

**Status:** Proposed — §1–§7 reviewed and closed for spec S6 2026-09-27 (see Review section below).
Still Proposed overall per the owner's ruling that every ADR here is reviewed again, separately,
before it is treated as Accepted (owner, 2026-09-26, request 04 statement #22).
**Date:** 2026-09-26
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #2, #12–#15
**Builds on:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md);
[ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §3 ("a step not yet live must not appear in anyone's Inbox" — extended to questions, not a second rule);
[ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) (routing table and kinds — kept);
[ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) (replay / append, auto never answers — kept).
**Would supersede by name:** [ADR 0204](0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md)
§1's sentence "'Upstream or downstream' is not a separate concept" and §4 (non-blocking questions).
**Extends, does not narrow:** [ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)'s
per-persona register (corrected 2026-09-26, request 04 statement #25 — the owner's "tech or
non-tech" names what a given persona's register happens to be, not a second, persona-independent
pair of registers) — §7 below widens it to cover handover sections, not just questions.

## Context

Verified live on dossier 422e003c: a `qa_test_owner` and a `security_compliance` question stayed
pending across two planning runs, independent of which step was live — `_open_planning_question_gates`
(`plan_submissions.py:96`) reads no sequence state. The owner: questions "popping up left and right
of the live gate" (#2).

## Decision (proposed)

1. **Every question is tagged with the stage it belongs to**, decided by the AI in the same call that
   writes the question — no extra call (#14: "use llm anywhere you think its needed").
2. **Earlier stage (left):** the question opens now and **locks the whole live stage** — no section
   of it can be signed — until answered (#12). Answering **never reopens** the earlier gate (#13);
   the answer is appended to that stage's handover and its signature is marked "changed after
   signing" (ADR 0214's pattern).
3. **Later stage (right):** no row exists until that stage goes live — the same absence rule as
   ADR 0185 §3. It then opens with that stage.
4. **The Implementation line:** every question belonging before Implementation must be answered
   before Implementation's gate can open; questions belonging after wait for their stage (#14).
5. **Live stage:** the question opens now and must be answered before that stage's gate can pass.
6. **Every question blocks.** There are no non-blocking questions (#15); `blocking` stops being a field.
7. **The register follows the answering persona, short and precise** (#13, corrected 2026-09-26 by
   #25 — not a register picked independent of who reads it): a question, its options, and every
   handover section the AI writes are framed in that persona's own register. "Tech" and "non-tech"
   name what a given persona's register happens to be, not two fixed modes the writer chooses
   between. No over-explaining.

## Rejected alternatives

- **Lock only the related section** — the owner chose the whole live stage (#12).
- **Reopen the earlier gate** — stalls everything; the owner ruled no (#13).
- **Show later-stage questions early, disabled** — the Inbox rule is absence, not filtering (ADR 0185 §3).
- **Non-blocking questions** — none exist (#15).

## Review 2026-09-27 — §1–§7 closed for spec S6

Reviewed against source (`_open_planning_question_gates` `plan_submissions.py:96-213`,
`GATE_QUESTION_ROUTING`/`QUESTION_KIND_OWNERS`/`PERSONA_QUESTION_REGISTER`/`GATE_QUESTION_RULES_TEXT`
`personas.py:154-377`, `REQUEST_STAGES`/`STAGE_OF_PERSONA`/`stage_gate_passed`/`section_artifact_ready`
`_helpers.py:1428-1719`, `request_sequence`/`_open_next_sequence_step` `_helpers.py:1779-1860,4761-4778`,
the four `_open_next_sequence_step` call sites `_helpers.py:4401,4412,4522,4690`, the question parser
`feature_planning.py:590-650`, the intake caller `dossier.py:319-487`, `staleness.py`'s existing
`stale`/`mark_ratification_stale` column (migration `0025_approval_staleness.py`), and the build-time
admission gate `require_admitted_packet`/`cmd_build` `plan_build.py:854-896`) and against the
contract's S6 row ("Stage tag on every question; left locks, right absent, Implementation line, all
blocking, two registers"; acceptance: "The 422e003c pattern cannot recur: a later-stage question has
no row"). No open question blocks writing S6's spec:

- **The "stage" this ADR tags a question with is a new, second dimension — not the field
  `_open_planning_question_gates` already writes.** `payload["stage"]`/`GATE_QUESTION_ROUTING`'s keys
  (`"plan"`, `"level-2"`, `"intake"`, `"build"`) name *which mechanism produced the question*
  (ADR 0197 §2's own words: "the routing table keys on the producing stage, not the resolved approval
  type"), not *which of `REQUEST_STAGES`'s seven keys the question is about*. A Design-run question
  about test adequacy can legitimately belong to Verification. §1's "the stage it belongs to" is
  **accepted as a new field, `target_stage`**, one of `REQUEST_STAGES`'s keys — orthogonal to the
  existing producing-stage `stage`, added beside it on the same question dict and the same
  `patch_data`, never replacing it (`GATE_QUESTION_ROUTING`'s per-mechanism admission check is
  unaffected).
- **The tag format extends the existing `[persona|kind]` line to `[persona|kind|target_stage]`,
  parsed the same permissive way persona/kind already are.** `_QUESTION_LINE_RE`'s existing tag
  capture, `feature_planning.py:619-632`, already partitions `raw_tag` on `"|"` for persona/kind; a
  second partition on the kind half yields the (optional) third field. An absent or out-of-vocabulary
  `target_stage` degrades the same way an out-of-vocabulary persona/kind already does today
  (`feature_planning.py:625-635`) — logged, left unset — **never** a 422 at parse time (422 stays
  reserved for `GATE_QUESTION_ROUTING`'s open-time persona×kind×mechanism-stage check, ADR 0197 §3;
  adding a *second* open-time 422 axis for `target_stage` is this spec's own call, VD1). The intake
  caller's hand-built question dicts (`dossier.py:466-476`, from `brief["decisions_needed"]`, itself
  parsed by `ProductUnderstandingAgent`, `product_understanding.py:125-231`) need the same third field
  threaded through — that parser already carries its own persona/kind extraction to widen in step.
- **An unset `target_stage` needs a real default, not a blank.** Every existing producer already asks
  from inside one mechanism stage that maps onto exactly one `REQUEST_STAGES` key in the common case
  (`intake`→`intake`, `plan`+`phase=analysis`→`analysis`, `plan`+`phase=design`/`level-2`→`design`,
  `build`→`implementation`) — this spec's own call for the default, not a re-ask: an unset
  `target_stage` reads as that mapping's value, so every question asked today (before any producer is
  taught to tag explicitly) keeps behaving exactly as if it belonged to the stage that is asking it —
  the status quo, degraded forward rather than backward.
- **"Left locks the whole live stage" and "live stage blocks its own gate" are the same check, not
  two.** `REQUEST_STAGES`'s key order is itself the stage order (Intake, Triage, Analysis, Design,
  Implementation, Verification, Release readiness — the dict's own insertion order, `_helpers.py:1454`)
  — no separate ordinal table is needed. §2 and §5 collapse into one rule added to
  `stage_gate_passed`: a stage's gate cannot pass while any **pending** `planning_question` approval
  on this dossier carries a `target_stage` whose index is `<=` this stage's index. This is a
  **new guard prepended to `stage_gate_passed`** (`_helpers.py:1662`), before its existing
  `release_readiness`/generic-signer branches — it narrows every stage the same way, including
  `release_readiness`'s bespoke branch (unit U35), so it belongs above both, not inside either.
- **"Right is absent until its stage" is a real new mechanism — not reducible to the read-side
  filtering `request_sequence` already does for signer steps.** A signer step is never even *shown*
  early because its gate is never even *opened* early — `_open_next_sequence_step`
  (`_helpers.py:4761`) is the one place that opens a live step's gate, called from exactly four sites
  after something resolves (`_helpers.py:4401,4412,4522,4690`). A `planning_question`, by contrast, is
  opened by whichever producer is running *right now*, regardless of what is live — there is no
  existing "wait to open" path for it. **Accepted**: a later-`target_stage` question is not passed to
  `_open_planning_question_gates` at all when drafted; it is appended to a `pending_stage_questions`
  list on the dossier's own meta blob (`merge_dossier_meta`, the same free-form JSON store
  `intake_question_error`/`suggestion_error`/etc. already use — no migration, no new table) keyed by
  `target_stage`. `_open_next_sequence_step` gains one line: after computing the newly-live stage key,
  flush and open (via `_open_planning_question_gates`) every entry in that stage's queue — the same
  choke point every signer gate already opens through, extended rather than duplicated.
- **The Implementation line is not a new state machine — it is a fail-closed pre-flight at the one
  place a build can start.** Nothing in `REQUEST_STAGES["implementation"]` carries a signer turn (its
  `signers` list is `[]`; ADR 0216's own Review already left the Tech Lead slot deliberately unbuilt),
  so the collapsed left/live rule above has no natural stage of its own to attach to for
  Implementation — a build can be kicked off between Design's gate passing and Verification's gate
  ever going live, the same gap the ADR 0216 Review already named. **Accepted**: the guard is a
  `PacketAdmissionError`-shaped refusal (`agent_core/packet_admission.py`, the exact fail-closed shape
  `require_admitted_packet` already raises and `cmd_build` `plan_build.py:868-872` already prints and
  exits non-zero on) added alongside `require_admitted_packet`'s existing check in `cmd_build`: any
  dossier-scoped pending `planning_question` whose `target_stage` precedes `"implementation"` in
  `REQUEST_STAGES`'s order refuses the build before anything is read or any run recorded — mirroring,
  not duplicating, the unconditional admission check already there. No change to `REQUEST_STAGES`
  itself, no new signer.
- **§6 is a confirmation, not new work — `blocking` is already dead code.** Neither
  `_open_planning_question_gates` nor `submit_plan` nor `cmd_build`'s clarifying-questions branch
  (`plan_build.py:457-476`) ever reads `q.get("blocking")` before deciding whether to open a gate —
  every parsed question already opens one regardless of the flag (verified by tracing every call site
  that produces or consumes it: `feature_planning.py:648`, `product_understanding.py:231`,
  `dossier.py:471`, none read downstream). **Accepted**: retire the field and the `[blocking]`/
  `[assumed: <option>]` trailing-marker parse (`_TRAILING_BLOCKING_RE`/`_TRAILING_ASSUMED_RE`,
  `feature_planning.py:326-330`) along with `assumed_option` — dead code superseding ADR 0204 §4 in
  fact, not only in name. This is this spec's own Evaluation Criterion (a grep for the retired names
  returns nothing), not a re-derivation of the ADR's own call.
- **§7's extension is scoped to the dossier sections a persona already owns, not every string an
  agent writes.** `CONDITIONAL_SECTION_PERSONA`/`_LEGACY_SECTION_PERSONA` (`_helpers.py:1404-1409,1544-
  1547`) already name which persona reads which handover section (`01`→business_stakeholder,
  `10`→qa_test_owner, `11`→tech_lead, `12`→domain_expert; `03`→product_manager). **Accepted**: the
  producer prompt that drafts each of those sections' text (`FeaturePlanningAgent` for `11`/`12`,
  `ProductUnderstandingAgent` for `01`/`03`'s Triage brief) is given that section's owning persona's
  `PERSONA_QUESTION_REGISTER` entry as framing context, the same rendered-once/read-everywhere shape
  `GATE_QUESTION_RULES_TEXT` already uses for questions (`scripts/render_agent_rules.py`'s
  `ast.literal_eval` extraction, unchanged). **Exact prompt wording is this spec's own call** (VD-level,
  not re-opened here), the same deferral S4's review already made for Analysis-format wording.
- **What this review does not resolve, correctly left to S6's own Verified Decisions:** the exact
  shape of the `pending_stage_questions` meta key (one list keyed by `target_stage`, or one list with
  each entry carrying its own `target_stage` — a pure storage-format choice with no product-shape
  consequence), and whether the Implementation-line guard also needs a server-side twin for a
  hosted-triggered build (`agent-cli build` invoked by a job rather than a person at a terminal) or
  whether `cmd_build`'s own client-side check already covers every build entry point — this spec's own
  read of `plan_build.py`'s call graph, not a fresh product question.
- This closes the review S6 needs. S7–S8 remain their own reviews.

## Correction 2026-09-27 — two flush gaps strand queued questions permanently (review of the built code, units U35/U36)

The review session that found ADR 0216's `pr_url` provenance error (its Correction, above) also
found two independent gaps in `_open_next_sequence_step`'s flush (`_helpers.py:4901-4903`), the one
choke point this ADR's §3 relies on to drain `pending_stage_questions`. Neither was named in this
ADR's own Review section above; both are silent, permanent loss, not a crash:

1. **A question tagged `[persona|kind|implementation]` is never opened.** Implementation's only
   signer (`ux_designer`/`ui_review`) has `sequence_order=None` by design (ADR 0216 §2's own Review:
   the Tech Lead ordering conflict left it deliberately unbuilt), so `STAGE_OF_PERSONA` never maps
   anything to `stage="implementation"`, and no sequenced step can ever carry that value. The flush
   line only fires for the current `live_stage` — which can therefore never be `"implementation"` —
   so a question queued under that key sits in `pending_stage_questions["implementation"]` forever;
   confirmed the only reader of that meta key anywhere in the repo is this one flush call.
2. **A legacy (pre-sequence, ADR 0185 §7) dossier never flushes any queued question, for any
   stage.** Its live-step dict (`_helpers.py:1924`, `request_sequence`'s legacy branch) carries no
   `stage` key at all — only `key/persona/kind/state/user_ids` — so `live_stage` is always `None` for
   these dossiers and the same flush line never runs, independent of gap 1.

**Owner ruling 2026-09-27**: fix in the same session as ADR 0216's `pr_url` correction — "include in
the same fix session" — since both are the same root class of bug (a stage-matching gap in
`_open_next_sequence_step`'s flush), not two separate rulings.

**Implemented same session**, both in `_open_next_sequence_step` (`agent_monitoring/api/_helpers.py`):

- Gap 1: `cmd_build` now flushes `pending_stage_questions["implementation"]` itself, at the same
  point it writes the build's PR back to the dossier (ADR 0216's Correction, above) — that call is
  Implementation's one real "this stage is live" moment even though it has no sequenced signer step,
  so there is no second flush site added to `_open_next_sequence_step` for this case.
- Gap 2: `_open_next_sequence_step` now flushes every stage the legacy dossier's queue holds, at
  once, when `live_stage` is empty and the dossier is not `sequenced` — a legacy dossier has no
  single stored live stage to match one at a time, unlike gap 1 which has one clear trigger moment.

No change to `request_sequence`'s return shape, no migration, no new signer.

**A third instance of the same gap was found by a follow-up review of this fix, same
session**: `release_readiness` has `signers: []` by the identical design as `implementation`
(both are read via a bespoke `stage_gate_passed`/`section_artifact_ready` branch, never a
signer tuple — ADR 0216 §2's own Review), so it can never be a sequenced `live_stage` either,
and a question tagged `[persona|kind|release_readiness]` — a value the routing vocabulary
explicitly teaches the model — queued and was never opened, on a sequenced dossier, exactly
the same silent-loss shape as gap 1. Fixed the same way: `_maybe_open_closing_gate`
(`_helpers.py:4266` — the function that opens the closing go/no-go gate, release_readiness's
one real "this stage is live" moment) now flushes `pending_stage_questions["release_readiness"]`
itself, immediately after it creates that gate. All three gaps (`implementation`, legacy
dossiers, `release_readiness`) are now closed; no other `REQUEST_STAGES` key shares this
`signers: []` shape, so no fourth instance is expected.
