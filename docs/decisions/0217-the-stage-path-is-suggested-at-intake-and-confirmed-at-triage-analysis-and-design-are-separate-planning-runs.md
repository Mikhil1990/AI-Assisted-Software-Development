# 0217. The stage path is suggested by AI at intake and confirmed at Triage; Analysis and Design are separate planning runs

**Status:** Accepted — owner review 2026-10-18 (later ADRs only add to it, except where noted below). Earlier review history: §1, §2, §4 reviewed and closed for spec S3 2026-09-27; §3 reviewed and closed
for spec S4 2026-09-27 (see the two Review sections below).
**Amended by:** [ADR 0269 (Triage approver)](0269-the-triage-approver-may-add-a-stage-the-ai-dropped-not-only-remove-one.md) — the approver may add a stage the AI dropped.
**Date:** 2026-09-26
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #8, #18
**Builds on:** [ADR 0216](0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) (the stages);
[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) (the kind label);
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3 (proposed at open-dossier, ratified at level-1 — the same shape, extended to stages).
**Would amend:** [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §2 (the LLM pass orders personas → it proposes the stage path and, per stage, who is attached).

## Decision

1. **The path is suggested, not hardcoded per kind.** Right after a request is submitted, the
   open-dossier pass suggests which stages this request needs (e.g. a bug with no Design) and who
   is attached to each (#18). It is written into the Intake handover. Fail-open to the full path
   when the pass fails, recorded on the request (ADR 0183 §3's posture).
2. **The PM confirms the path at Triage**, in the same signed section as kind, people and repos.
   Confirming may drop or add stages; it never reorders them.
3. **Analysis and Design are two Feature Planning runs** (#8). The design run starts only after the
   Analysis gate has passed, and reads the signed Analysis handover as its input.
4. **The requested kind, the suggested kind and the approved kind are all kept** on the Triage handover.

## Rejected alternatives

- **A fixed path per work type** — the owner chose AI suggestion at intake (#18).
- **One planning run producing both handovers, Design gate held back** — the owner chose separate (#8).

## Review 2026-09-27 — §1, §2 and §4 closed for spec S3; §3 stays Proposed for S4

Reviewed against source (`_compute_and_store_required_personas` and
`compute_required_personas` `agent_core/cli/dossier.py:288-481`,
`agent_core/agents/product_understanding.py:481-725`; `_approve_level_1_decision`
`agent_monitoring/api/_helpers.py:4789-5015`; `ApproveRequest`, `DossierOpenRequest`
`_helpers.py:234-308`; `REQUEST_STAGES` `_helpers.py:1437-1488`, built by phase-b/74) and
against the contract's S3 row. No open question blocks writing S3's spec and task files:

- **§1 (the path is suggested, not hardcoded, and fails open to the full path) is a sixth
  side-channel on a call that already has five.** `compute_required_personas` already
  returns `required_personas` plus four independently-parsed, independently-fail-open
  halves added over three specs (`brief`/`terms`/`constraints`/`ux_intent` — U15, U24,
  U25). A `stage_path` list, validated against the closed `REQUEST_STAGES` vocabulary the
  same way `required_personas` is validated against `REQUIRED_PERSONA_VOCABULARY`, is the
  same shape of addition — no new agent, no new LLM call. **Accepted**, with one
  correction to the ADR's own fail-open posture: elsewhere on this call an empty/failed
  result is a *legal* answer (an empty persona set opens zero gates, ADR 0100 §3). A
  *stage* path cannot fail open to empty the same way — an empty path would make every
  stage's gate look unreachable. §1's own text already says the right thing ("fail-open
  to the full path when the pass fails") — S3's spec makes that the literal default
  (`list(REQUEST_STAGES)`), not silently reused as the persona convention.
- **§2 (the PM confirms at Triage, in the same signed section as kind, people, repos) is
  a fourth field on a parameter list that already has three.** `_approve_level_1_decision`
  already accepts `ratified_personas`, `ratified_repos` and `work_kind` on the same
  `level_1_decision` approval, each filtered through its own computed set
  (`ratified_repos` keeps only names present in `computed_repos`, never invents one) and
  each recorded on the same approval's `patch_data`. A `ratified_stages` parameter
  filtering through the computed `stage_path.proposed` set is the same pattern.
  **§2's own text also settles the one question a naive copy of `ratified_repos` would
  get wrong**: repos may be trimmed *and reordered has no meaning for a set*, but stages
  have a fixed order (ADR 0216 §2's table) and §2 says confirming "never reorders them" —
  so `ratified_stages` must restore `REQUEST_STAGES`'s own key order for whatever subset
  the PM keeps, not echo back the order the request body happened to list them in.
  **Accepted**, with that ordering rule made explicit as this spec's own VD rather than
  left implicit.
- **§4 (requested / suggested / approved kind, all kept) has no owner statement of its
  own in the Decision list — unlike §1–§3, which each cite one.** Read against what
  already exists, it is not a new ask: `dossiers.work_kind` at creation is the
  *requested* kind (D15, ADR 0104); a level-1 signer's override, recorded in
  `_record_work_kind_correction`'s `history`, is already how the *approved* kind is
  kept apart from the requested one. What is missing is the middle term — nothing today
  computes a *suggested* kind independent of what the requester typed. Read next to §1,
  the reason is structural, not a separate feature: the same pass that suggests a stage
  path is a kind judgment already (skipping Design is a claim about what kind of work
  this is), so a `suggested_kind` that names when the model's kind judgment disagrees with
  the requester's own label is the natural seventh side-channel on the same call, using the
  same `WORK_KINDS` vocabulary check `DossierOpenRequest`'s route already runs. **Accepted
  as a direct extension of §1, not deferred as a separate ADR** — it shares §1's call,
  its fail-open discipline, and its Triage-handover destination; there is nothing in it
  that a further review would decide differently.
- **§3 (Analysis and Design are two Feature Planning runs) is not reviewed here.** The
  contract scopes it to **S4** ("Split planning"), which depends on S2 alone, not on S3 —
  the stage-path computation this spec builds and the run-splitting §3 asks for are
  independent changes to different call sites (`_compute_and_store_required_personas` vs.
  `agent_core/cli/plan_build._run_feature_planning`). §3 stays **Proposed**.
- **What this review does not resolve, correctly left to S3's own Verified Decisions:**
  whether the "kind judgment" half of the call ever *changes* `stage_path.proposed`
  (i.e., does the model reconcile its own suggested kind with its own suggested path
  before returning either) or the two are computed independently and may disagree on the
  wire — the safer, more debuggable answer (independent, possibly-disagreeing halves,
  same discipline the other four halves already use) is this spec's own call, not
  re-opened here.
- This closes the review S3 needs. S4–S8 remain their own reviews.

## Review 2026-09-27 — §3 closed for spec S4

Reviewed against source (`_run_feature_planning`/`cmd_plan`/`cmd_level_2`/`_handoff_scope_text`
`agent_core/cli/plan_build.py:82-703`; `FeaturePlanningAgent`/`DEFAULT_SYSTEM_PROMPT`
`agent_core/agents/feature_planning.py:1-140`; `submit_plan`
`agent_monitoring/plan_submissions.py:255-472`; `PACKET_TYPES["feature_spec"]`
`agent_monitoring/packet_types.py:86-108`; `section_artifact_ready`, `SECTION_ARTIFACT_MISSING_REASON`
`agent_monitoring/api/_helpers.py:1543-1617`; `api_ratify_dossier_section`
`agent_monitoring/api/_app.py:5459-5520`; `require_admitted_packet`, `api_sign_packet`
`agent_core/packet_admission.py:92-186`, `agent_monitoring/api/_app.py:5126-5163`) and against the
contract's S4 row. No open question blocks writing S4's spec and task files:

- **Today there is only one Feature Planning run, and it already conflates Analysis and Design.**
  `_run_feature_planning` makes one `FeaturePlanningAgent` call that emits plain-summary,
  alternatives, risks, terms, decisions **and** the Spec Plan **and** the Task File in a single
  reply (`DEFAULT_SYSTEM_PROMPT` Format B), then writes **one** `feature_spec` packet carrying all
  of it and opens `feature_spec_build` immediately (`submit_plan`). `section_artifact_ready`'s
  `"analysis"` branch (spec phase-b/75 VD1) currently reads this the same packet exists ⇒ populated"
  — it was written as an honest placeholder for today's one-run reality, not a resolution of §3.
  §3 ("Analysis and Design are two Feature Planning runs") is therefore not a wrapper around an
  existing split; it is the change that creates the split.
- **The split is two `agent-cli plan` invocations, not two submissions inside one.** The contract's
  proof — "Job log order on a new request" — only makes sense if Analysis and Design are separately
  dispatchable and separately timestamped. `_run_feature_planning` already threads a `stage`
  parameter ("plan"/"level-2") through to the question payload (unit U16) — S4 does not reuse that
  parameter (it names *which CLI path produced this*, not *which planning phase this is*) and
  instead adds its own `--phase {analysis,design}` flag, **defaulting to today's unchanged
  single-run behaviour when omitted** (VD1) — the ticket ingress, `cmd_level_2`, and any bare local
  or CI `plan` keep working byte-for-byte; only a request-scoped dossier plan run, which the S3-built
  stage path now knows to expect two runs for, passes the flag.
- **One packet type, submitted twice, the second superseding the first — no seventh `PACKET_TYPES`
  entry.** `packet_types.py`'s own module docstring calls a seventh type "a decision change, not a
  convenience" (unit D13, ADR 0099 §3). Analysis's output (summary, acceptance criteria, risks,
  terms, decisions — everything Format B already emits except the Spec Plan and Task File) fits
  `feature_spec`'s existing required/optional fields with the two file-shaped fields simply absent;
  Design's later submission **supersedes** it with `supersedes_packet_id`, the exact mechanic
  `submit_plan` already runs for a Tech-Lead-sent-back resubmission (unit R19 tasks/07). No new type,
  no migration.
- **`feature_spec_build` must not open on an Analysis-only packet.** `submit_plan` today
  unconditionally opens that approval per packet — correct for a Design submission (it *is* the
  build gate), wrong for an Analysis one (no spec or tasks exist yet to build). §3's spec adds an
  `analysis_only` argument to `submit_plan` that skips the approval and does not require a task
  file; the Design submission clears it and opens the gate exactly as today.
- **Domain Expert's §12 ratify is the Analysis gate, and it is what must trigger the Design run —
  not a human remembering to run it.** `api_ratify_dossier_section` already runs
  `section_artifact_ready` before flipping §12 (spec phase-b/75); S4 extends that same call, once
  the flip succeeds, to (a) sign the current `feature_spec` packet — via `db.sign_packet` called
  from server code with the ratifying identity, the same "cut/flip-and-sign in one call" shape
  `_approve_level_1_decision` already uses for `repo_handoff` and `api_declare_packet_absent` uses
  for an absence declaration (`api_sign_packet`'s "only way" docstring is about the generic
  human-initiated route; a decided server action signing what it just approved is the established
  second path, not a new one) — and (b) `db.create_job(action="plan", argv=["--phase", "design",
  "--analysis-packet-id", <id>, "--dossier-id", dossier_id, ...])`, the same in-process
  `db.create_job` shape `_enqueue_auto_persona_decision` already uses from this file, `"plan"`
  already being in `ALLOWED_HTTP_JOB_ACTIONS`. The Design run then admits that packet id through
  `require_admitted_packet(expected_type="feature_spec")` exactly as `cmd_level_2` admits a
  `repo_handoff` — `REFUSAL_UNSIGNED` is what stops a manually-invoked `--phase design` from running
  before §12 has ratified; no second, hand-rolled gate check is needed.
- **§12's own missing-artifact check gets a real content check as a side effect, not a new ask.**
  `SECTION_ARTIFACT_MISSING_REASON["12"]` already reads "requirements and acceptance criteria are
  not both present yet", but `section_artifact_ready`'s `"analysis"` branch only checks packet
  *existence* — and `_run_feature_planning` today hard-codes `"acceptance_criteria": []` regardless
  of what the model produced, so the field the packet type calls *required* has never actually been
  required. S4's Analysis format prompt adds an `## Acceptance Criteria` heading the parser fills
  the payload key from, and `section_artifact_ready("analysis", …)` is corrected to check that key
  is non-empty — closing a gap phase-b/75 inherited rather than created (Review Note, not a fault of
  that spec: VD1 there names this exact check as "packet exists ⇒ populated", flagged as the one
  placeholder assumption in that spec's own list).
- **What this review does not resolve, correctly left to S4's own Verified Decisions:** the exact
  Analysis-format prompt wording (a new Format C on `FeaturePlanningAgent`, or a `phase` argument to
  the existing Format B prompt that tells it which half to emit) — both keep the single agent class,
  the choice is prompt-authoring, not architecture, and is this spec's own call.
- This closes the review S4 needs. S5–S8 remain their own reviews.
