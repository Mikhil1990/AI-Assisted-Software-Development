# Spec Plan: every question carries the seven-stage lifecycle it belongs to — earlier locks the live stage, later stays absent, Implementation waits, nothing is non-blocking

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U36** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S6** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0218](../../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md)
§1–§7 (reviewed and closed for this spec 2026-09-27 — see the ADR's Review section).
**Builds on:** [phase-b/74](../74-stage-table-and-sequence-engine/spec-plan.md) (`REQUEST_STAGES`,
`stage_gate_passed`, `_open_next_sequence_step`, `request_sequence`), [phase-b/75](../75-stage-handover-and-section-signatures/spec-plan.md)
(`section_artifact_ready`), unit U16/ADR 0197 (`GATE_QUESTION_ROUTING`, the `[persona|kind]` tag and
parser), unit U19/ADR 0203-0204/0206 (the per-persona register, the intake question-opening path).
**Status:** `built` · 2026-09-27 · unit U36 · tests 686 · one session, `tasks/01` → `tasks/02`, no
migration, uncommitted. `uv run pytest` run 2026-09-27 at the owner's explicit instruction
(superseding the prior "batch with S8" deferral): 686 passed, 3 failed, 12 skipped. All 3 failures
(`test_sandboxed_materialize_public_repo_end_to_end`,
`test_hosted_connection_onboards_via_sandbox_and_persists_every_step_done`,
`test_product_description_derivation_still_hard_fails_without_llm_credentials`) are the known
pre-existing `codebase-memory-mcp` daemon-contention environmental issue ("CBM daemon is active or
starting but could not accept this client within 30000 ms"), unrelated to this spec — this session
touched zero source files. Task 01 EC5, task 02 EC8 and spec-level EC8 are therefore verified (suite
passes at the baseline modulo these 3 named, pre-existing, unrelated failures). Every other
Evaluation Criterion (task 01 EC1–EC4, task 02 EC1–EC7, spec-level EC1–EC7) was already verified with
a real signal in the prior session. All Evaluation Criteria are now verified — nothing committed or
pushed (K8).

---

## Start here

- **What this delivers, in one sentence:** a question the AI writes now names which of
  `REQUEST_STAGES`'s seven keys it is about (`target_stage`), independent of which mechanism asked
  it; a question about an earlier or the live stage opens now and blocks that stage's gate (never
  reopens once passed); a question about a later stage has no row until that stage goes live;
  Implementation refuses to start while any earlier question is still open; the vestigial `blocking`
  field is retired; and the persona register already used for questions is also used to draft the
  handover section that persona reads. **No SPA change** (the corner pop-up is S8's job; this spec
  only changes which rows exist and when, the same "the SPA has no consumer yet" shape phase-b/74's
  `request_stages_view.passed` field shipped in).
- **The session unit is two task files, one session** — the tag/parse half (`tasks/01`) has to land
  before the ordering half (`tasks/02`) can be exercised against real tagged questions, but neither
  touches a migration and the two-condition grouping rule (one migration per session; each task's
  criteria verified before the next starts) is satisfied trivially (zero migrations).
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
  first edit and report the real count; do not trust a number in this file.
- **What is genuinely true today, verified 2026-09-27 against source (the ADR's Review section runs
  this in full — summarized here for the task files):**
  - `_open_planning_question_gates` (`plan_submissions.py:96`) opens a gate for every question it is
    given, immediately, with no read of `request_sequence`/`REQUEST_STAGES` at all — the exact
    mechanism behind the 422e003c bug this ADR exists to close.
  - The `stage` a question already carries (`GATE_QUESTION_ROUTING`'s keys: `plan`, `level-2`,
    `intake`, `build`) names the *producing mechanism*, never one of `REQUEST_STAGES`'s seven keys —
    a second, new field (`target_stage`) is what this spec adds, not a repurposing of the existing one.
  - `blocking`/`assumed_option` (`feature_planning.py:326-330,609-650`, `product_understanding.py:231`,
    `dossier.py:471`) are written by every producer but read by none before opening a gate — already
    dead weight, confirmed by the ADR's Review, not rediscovered here.
  - `REQUEST_STAGES`'s own key order (`_helpers.py:1454`) is already the stage order; no second
    ordinal table is needed anywhere in this spec.
  - `_open_next_sequence_step` (`_helpers.py:4761`, four call sites) is the one existing choke point
    that opens a signer gate the moment its stage goes live — the natural, single place to also flush
    a later-stage question's queue, per the ADR's Review.

## Verified Decisions

Implementation-shape only — the ADR's Review already closed the product-shape questions (see that
Review section). These are this spec's own calls, editable in place with a dated note if a later
step needs to revise one.

- **VD1 — the tag format is `[persona|kind|target_stage]`, and an unknown or absent `target_stage`
  degrades exactly like an unknown persona/kind already does: logged, left unset, never a 422 at
  parse time.** The open-time 422 (`GATE_QUESTION_ROUTING`, ADR 0197 §3) stays scoped to
  `(mechanism-stage, persona, kind)` — this spec adds no second open-time refusal axis. A parse-time
  warning is enough: the default (VD2) always yields a legal value.
- **VD2 — an unset `target_stage` defaults to the `REQUEST_STAGES` key its own producing mechanism
  already implies**, one fixed table: `intake`→`intake`, `plan`(`phase=analysis`)→`analysis`,
  `plan`(`phase=design`)/`level-2`→`design`, `build`→`implementation`. Every question asked before a
  producer is taught to tag explicitly keeps behaving exactly as it does today — the status quo is
  the fallback, not a blank.
- **VD3 — `pending_stage_questions` lives on the dossier's existing free-form meta blob** (the same
  `merge_dossier_meta` JSON store `intake_question_error`/`suggestion_error`/`heading_error` already
  use), one list per `target_stage` key, each entry carrying the full argument tuple
  `_open_planning_question_gates` needs (`questions`, `replay_action`, `replay_argv`, `stage`,
  `asked_by`) so flushing it later is a direct call, not a reconstruction. No migration.
- **VD4 — the left/live lock is one guard prepended to `stage_gate_passed`, not two.** Before its
  existing `release_readiness` branch and its existing generic-signer loop, `stage_gate_passed` reads
  every **pending** `planning_question` approval on this dossier; if any carries a `target_stage`
  whose `REQUEST_STAGES` index is `<=` the stage being asked about, the function returns `False`
  immediately, regardless of what its own branches would otherwise say. This single guard realizes
  both §2 ("left locks the live stage") and §5 ("live blocks its own gate") — they are the same
  condition at two different calling stages, not two mechanisms.
- **VD5 — answering an earlier-stage question never reopens that stage's own already-resolved
  signature; VD4's guard is what unblocks the *current* live stage, and that alone is the fix this
  spec ships.** The ADR's own "marked changed after signing" language (ADR 0214's pattern) names a
  *display* concern (a resolved signer should be told their signature now sits beside an appended
  answer) with no SPA surface to show it yet (same "no consumer" shape as phase-b/74's `passed`
  field) — this spec appends the answer to the earlier stage's handover (the existing
  answer-appends-to-brief path, ADR 0198, already does this) and stops there; a `stale`-style flag on
  the earlier signature is deferred to whichever step gives it a reader, named here so it is not
  silently dropped.
- **VD6 — the Implementation-line guard is a `PacketAdmissionError`-shaped refusal added to
  `cmd_build`, beside its existing `require_admitted_packet` check, not a new signer or a new
  `REQUEST_STAGES` row.** `REQUEST_STAGES["implementation"]["signers"]` stays `[]` (VD4's guard has
  no live-stage turn of Implementation's own to attach to, since Implementation never appears as a
  step in `request_sequence`'s loop — verified by the ADR's Review). `cmd_build` (`plan_build.py:854`)
  gains, immediately after its existing admission check, a read of every pending `planning_question`
  on `args.dossier_id` whose `target_stage` precedes `"implementation"` in `REQUEST_STAGES`'s order;
  any hit refuses the build with the same printed-refusal-and-exit-1 shape `require_admitted_packet`
  already uses. This is a client-side (`agent-cli build`) check reading server state through the same
  channel `require_admitted_packet` already opens — no second, hosted-only enforcement point exists
  today for a build to start through, so none is added here (Review Note territory: **do not** invent
  a server-side twin speculatively — if a headless/job-triggered build path is found to bypass
  `cmd_build` entirely, that is a scope surprise to report, not to silently patch around).
- **VD7 — §6 is deletion, not a feature flag.** `_TRAILING_BLOCKING_RE`, `_TRAILING_ASSUMED_RE`, the
  `blocking`/`assumed_option` locals in `feature_planning.py`'s parser, the `"blocking"` key
  `product_understanding.py` writes onto `decisions_needed` entries, and the `"blocking":
  d.get("blocking", True)` line in `dossier.py`'s intake question-building are all removed outright —
  no `blocking` key is written or read anywhere after this spec, confirmed by grep (Evaluation
  Criteria).
- **VD8 — §7's register widening touches exactly the four persona-attributed sections that already
  have an owning persona on record** (`CONDITIONAL_SECTION_PERSONA`/`_LEGACY_SECTION_PERSONA`:
  `01`→business_stakeholder, `03`→product_manager, `11`→tech_lead, `12`→domain_expert): the prompt
  that drafts each section's text is given that persona's existing `PERSONA_QUESTION_REGISTER` entry
  as framing context, rendered the same way `GATE_QUESTION_RULES_TEXT` already is
  (`scripts/render_agent_rules.py`'s `ast.literal_eval` extraction — unchanged). Section `10`
  (`qa_test_owner`) is test evidence, not AI-drafted prose, and is out of scope. Exact prompt wording
  is this task's own call, not re-opened here (mirrors phase-b/77's deferral of Analysis-format
  wording).
- **VD9 — no migration.** Every new field rides existing JSON (`patch_data`, dossier meta). If a
  future step needs a queryable column this spec does not have, that is a scope surprise to report at
  session close, not to quietly add here.

## Steps

1. **`tasks/01` — tag, parse, default, and retire `blocking`.** Extend the `[persona|kind]` tag to
   `[persona|kind|target_stage]` in `feature_planning.py`'s parser and `product_understanding.py`'s
   `decisions_needed` extraction (VD1); apply the mechanism→`target_stage` default table (VD2); thread
   `target_stage` through `_open_planning_question_gates`'s payload and `dossier.py`'s intake caller;
   delete the `blocking`/`assumed_option` parse path and every write site (VD7).
2. **`tasks/02` — ordering: left/live lock, right absence, the Implementation line, and the register
   widening.** Add the `pending_stage_questions` dossier-meta queue (VD3) and the deferred-open branch
   in `_open_planning_question_gates`'s callers (queue instead of open, when `target_stage` is not yet
   live); extend `_open_next_sequence_step` to flush the newly-live stage's queue; prepend the
   left/live guard to `stage_gate_passed` (VD4); add the Implementation-line refusal to `cmd_build`
   (VD6); wire the persona register into the four sections' drafting prompts (VD8).

## Review Notes

A naive read of "question stage tags and ordering" can pass while missing the real regressions:

- **Do not repurpose the existing `stage` field on a question for `target_stage`.** They answer
  different questions (which mechanism asked it, vs. which lifecycle stage it is about) and a test
  that conflates them will pass on every question asked from inside its own stage while silently
  breaking the exact cross-stage case (a Design-run question that is really about Verification) the
  ADR exists to handle.
- **A later-stage question must produce zero rows until its stage is live** — a test that checks "the
  question is not in the Inbox yet" without checking the underlying `db.list_approvals` row count
  would pass on a filtered-read implementation that still creates the row early, which is the exact
  alternative the ADR's Rejected alternatives ruled out ("show later-stage questions early, disabled").
- **Answering the live stage's own question must unblock only that stage** — a test must confirm a
  still-pending question tagged to a *different*, later stage does not also get cleared, and that an
  already-resolved earlier stage's signature is not touched by VD4's guard at all (it only reads
  *pending* rows).
- **The Implementation-line guard must fire on `target_stage` in `{intake, triage, analysis, design}`
  only** — a `verification`-tagged pending question must NOT block a build that has not reached
  Verification yet (Verification comes after Implementation in `REQUEST_STAGES`'s order; blocking on
  it would strand every build forever behind a stage that has not started).
- **Do not add a server-side enforcement point speculatively** (VD6) — verify `cmd_build` is genuinely
  the only build entry point before treating the client-side check as sufficient; if it is not, name
  the gap rather than quietly building a second check for one path and not the other.

## Evaluation Criteria

1. A question parsed with an explicit `[persona|kind|target_stage]` tag carries that `target_stage`
   verbatim on its stored `planning_question` payload — fixture parse, before/after.
2. A question parsed with no third tag field, or an out-of-vocabulary one, receives VD2's default for
   its producing mechanism, and the parser logs a warning for the out-of-vocabulary case only — never
   a 422.
3. `grep -rn '"blocking"\|assumed_option\|_TRAILING_BLOCKING_RE\|_TRAILING_ASSUMED_RE'
   agent_core/agents/feature_planning.py agent_core/agents/product_understanding.py
   agent_core/cli/dossier.py` returns nothing.
4. A fixture dossier with a **pending** `planning_question` tagged `target_stage="analysis"` makes
   `stage_gate_passed("analysis", …)`, `stage_gate_passed("design", …)` and
   `stage_gate_passed("verification", …)` all return `False`; the same fixture with the question
   resolved (approved or rejected) returns each stage to its otherwise-computed value.
5. A question drafted with `target_stage="verification"` while the live stage is `"design"` produces
   **zero** rows in `db.list_approvals` for that dossier at draft time (only queued in dossier meta);
   once the dossier's live stage reaches `"verification"`, the next call through
   `_open_next_sequence_step` opens exactly one `planning_question` approval carrying that question —
   exercised end to end on a fixture dossier, not asserted from the meta blob alone.
6. `cmd_build` refuses (non-zero exit, `PacketAdmissionError`-shaped message, no run record) when the
   target dossier has a pending `planning_question` tagged `intake`/`triage`/`analysis`/`design`, and
   proceeds normally with one tagged `verification`/`release_readiness` or with none pending.
7. The prompt that drafts each of sections `01`, `03`, `11`, `12` includes that section's owning
   persona's `PERSONA_QUESTION_REGISTER` text in its framing context — a fixture/script check
   confirming the rendered prompt string contains the expected register sentence for each of the four.
8. `uv run pytest` passes at the recorded baseline count plus any new fixtures; any pre-existing
   failure is named, not silently absorbed.
