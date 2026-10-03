# Approval Model

The data structure and state machine behind every HITL decision. Every row in
[hitl-decision-model.md](hitl-decision-model.md) is, or would be, an instance of what's described
here — so this is the document to change first when adding a persona gate.

**Legend:** ✅ built · ⚠️ partial · ⬜ not built.

## The core claim

An approval is **not a log entry.** Approving a `code_correction_patch` item causes
`apply_and_propose_patch()` to run inside the API request handler — the approval store is the
control plane that resumes a paused pipeline. This is why concurrency control (`RepoLock`) is a
correctness requirement and not a nicety, and why every new gate must be designed as *a pause with
a resume*, not *a checkbox after the fact*.

## Schema as built

`approvals` table (`agent_monitoring/db_sqlite.py` / `db_postgres.py` — identical in both):

| Column | Type | Purpose | Notes |
|---|---|---|---|
| `id` | TEXT PK | UUID4 | |
| `run_id` | TEXT FK → `runs` | Which run produced this decision | |
| `type` | TEXT | The gate — `code_correction_patch` (`code_correction_pr` was retired by [ADR 0180](../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md) — nothing produces it); the four dossier persona gates `feature_scope`/`feature_spec`/`test_coverage`/`ux_intent` (`_helpers.DOSSIER_GATE_TYPES`, `ux_intent` added unit D10 / [ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1 VD13); `level_1_decision` (unit D8/D15); `seam_change` and `drift_check` (unit D8, [ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4/§6); `section_ratification`/`profile_ratification` (units D1/D6). The full as-built list is [map/01](../constitution/product/map/01-feature-map.md) § Ratification gates | **The extension point.** A new persona gate is a new value here. |
| `status` | TEXT | `pending` \| `approved` \| `rejected` | Default `pending`. **Unchanged by unit D12** (ADR 0102 §1) — the six decision verbs map onto these same three values; `status` was deliberately not widened (~14 existing dispatch branches across two backends and the SPA read it) |
| `decision` | TEXT | The verb the reviewer actually invoked — `approve`, `approve_with_conditions`, `reject`, `kill`, `hold`, `recycle` (unit D12, ADR 0102 §1, revision `0045`) | `NULL` on every row resolved before this column existed, and on any row resolved through a path that predates the verb set. `hold` is the one verb that leaves `status` at `pending` — the row stays queued (S5's `age_days`/urgency still apply) with no `expires_at` (ADR 0102 §3) |
| `conditions` | TEXT | JSON array recorded by `approve_with_conditions` (unit D12, ADR 0102 §1, revision `0045`) | Travels with the approval and, when the caller names a packet, is copied onto that packet's `payload_json` too. **Nothing verifies a condition** — deliberate; a machine-enforced condition would need its own ADR |
| `pr_url` | TEXT | Set for PR-merge gates | |
| `reason` | TEXT | Free text, set on reject | **Mandatory for `reject`, `kill` and `recycle`** (one shared validation, `resolve_approval_decision`) |
| `patch_data` | TEXT | JSON: everything needed to **resume** the apply/test/push/PR flow — and, on an auto-resolved dossier gate (phase-b/17 unit S6 / [ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)), the recommendation payload `{auto: true, enabled_by, model, verdict, rationale, recommended_at}` | This is what makes approval a control action. Auto vs substitute vs individual is read from `patch_data.auto`, not a column |
| `created_at` | TEXT | | |
| `resolved_at` | TEXT | | |
| `resolved_by` | TEXT | *Who* resolved it (added revision `0005`, phase-d/03 D6) | Free text or a `users.id` — no hard FK |
| `persona` | TEXT | *Which persona this gate is for* (added revision `0007`, [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) | `NULL` except on the four dossier gate types below (`feature_scope`/`feature_spec`/`test_coverage`/`ux_intent`), and `seam_change`/`drift_check` (persona resolved from the seam's `owner_persona` / the affected section's accountable persona) |
| `assigned_to` | TEXT | *Which person this gate is assigned to* (added revision `0015`, [phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md) unit S2 / [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)) — resolved from `dossiers.claims_json`, backfilled on admin assignment (`POST /api/dossiers/{id}/assignments`, phase-b/15 unit S3 / [ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)) | `NULL` except on the four dossier gate types `feature_scope`/`feature_spec`/`test_coverage`/`ux_intent` (`_helpers.DOSSIER_GATE_TYPES`); `GET /api/approvals?assigned_to=me` filters on it. A dossier gate is resolved by the assignee **or** an org admin (tier-1b substitute, [ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5); a substitution is inferred (`resolved_by` is an admin and ≠ `assigned_to`), not stored. **Tier 3 (phase-b/17 unit S6 / [ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)):** an admin may turn one of these three personas to *auto* for one dossier (`dossier_persona_delegations` row); the `auto-persona-decision` job then resolves the gate from a model recommendation through the normal `approve_approval`/`reject_approval` path, `resolved_by` = the enabling admin |

### What the schema does not have

This list is the gap between [ADR 0003](../decisions/0003-persona-based-approval-routing.md) and the
database:

| Missing field | Consequence today | Needed for |
|---|---|---|
| **`expires_at`** | An approval can sit pending forever with no escalation | Notification SLA (Q26) |
| **`payload` / `thread`** | Only patches have structured data; a spec, question, or UI diff has nowhere to live | Rows 1–6 — **partly closed** by unit D10's `packets` table ([ADR 0099](../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §2): a `feature_spec`, `ux_intent` or `test_plan` document now has somewhere to live. A packet is **not** an approval row — it sits beside one, referenced by `patch_data.packet_id`; nothing about this schema changes |
| ~~`feature_spec_build` was offered, not required~~ | **Closed (unit D11 / [ADR 0101](../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md), spec phase-d/20 `tasks/01`, 2026-09-06):** the `feature_spec_build` gate opened a real PM approval, but `agent-cli build` performed **no admission check** — `--task-file X` bypassed it entirely. `cmd_build` now **requires** a signed `feature_spec` packet id (`--packet-id`) and **fails closed** without one (the shared `agent_core.packet_admission.require_admitted_packet`). The primary flow closes the loop: `cmd_plan` creates the `draft` packet, approving the gate signs it (`_approve_feature_spec_build_approval` — the approval *is* the human signing act, [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)), and `--packet-id` rides the enqueued build. No `--no-packet-check` override (VD3); this is **not** [ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s fail-open spool — reporting may fail open, admission may not | — |
| ~~queue-age / urgency~~ | **Closed (phase-b/27 unit S5 / [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) amendment):** `GET /api/approvals` derives `age_days` from `created_at` (no stored column); `urgency_raised_by｜urgency_reason｜urgency_raised_at` (revision `0022`) record a stakeholder other than the assignee flagging a pending item urgent *with a reason* — `POST /api/approvals/{id}/urgency`, `400` no reason, `403` self-raise, `409` resolved. No self-declared priority; no LLM in this path | — |
| ~~`feature_build_pr` opened with no QA gate~~ | **Closed (unit D13 / [ADR 0103](../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4, spec phase-d/22 `tasks/03`, 2026-09-06):** the `feature_build_pr` approval **is** the QA merge gate (VD8 — no new approval type). Immediately before it is created, and only when `qa_test_owner` is ratified, `cmd_build` admits a **signed** `test_plan` (drafted by Feature Build's self-check from the tests the diff actually adds, `producer='agent'`; only a human signature admits it, VD9). Unadmitted ⇒ exit non-zero, the already-open draft PR named in the refusal, **no `feature_build_pr` row** — a dangling draft PR with no gate is the failure this ordering prevents. The check sits at PR-gate-open, not Step 0 (the build produces the plan, so Step 0 would be circular) | — |
| ~~`supersedes`~~ | **Closed (unit D12 / [ADR 0102](../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §2, spec phase-d/21 `tasks/02`, 2026-09-06):** `packets.supersedes` (unit D10) links a regenerated packet to the one it replaces. `recycle` (unit D12) is what writes it in practice — the reviewer's reason is threaded verbatim into the producing agent's own input (feature request / task file / narration question) for `feature_spec`, `test_plan` and `deployment_view`, which regenerate for real; `ux_intent`/other `customer_upload`-or-`absent` packets are re-asked for instead (no agent to re-run), and `repo_handoff`/`feature_intent` refuse recycle outright (VD10/VD11 — no independently re-invokable producer). No cascade: packets derived from the recycled one are untouched | — |

`persona` is now **built**, scoped to phase-d/06's dossier flow (ADR 0022 — narrows root decision R3
for this flow only; every other route stays role-free). The pre-existing `code_correction_pr`
escalation it also covered is retired (ADR 0180). `decided_by` was **not** added as a separate column: the existing
`resolved_by` (added by spec 03, revision `0005`) already records *who* resolved any gate, including
the four persona-labeled ones — a second column recording the same fact would have been redundant
(phase-d/06 task 02 Before-you-start #2).

## State machine

```
                   agent produces something consequential
                                  │
                                  ▼
                            ┌───────────┐
                    hold ──▶│  pending  │◀──── notify_approval_created() → Slack ✅
                    (D12,   └─────┬─────┘      `decision` recorded, `status` untouched,
                     loops        │             row stays queued/ageing — no expiry (ADR 0102 §3)
                     back here)   │
       approve /       │       reject / kill / recycle
  approve_with_         │       (D12: `decision` distinguishes the three;
  conditions            │        all three still map to `status="rejected"`)
                    ▼               ▼
                    ┌───────────┐  ┌───────────┐
                    │ approved  │  │ rejected  │
                    └─────┬─────┘  └─────┬─────┘
                          │              │
        ┌─────────────────┤              ├──▶ reason persisted             ✅
        │                 │              ├──▶ pipeline stops (nothing applied) ✅
        ▼                 ▼              ├──▶ run status unchanged          ⚠️
  RESUME EXECUTION   push to PR          ├──▶ no PR write-back              ⬜ (decided, ADR 0013)
  (patch gate):      (comment/check/     ├──▶ regeneration from reason      ✅ (unit D12 — `feature_spec`/`test_plan`/`deployment_view` only)
  apply → sandbox    draft→ready) ⚠️     └──▶ consumer of the reason        ✅ (unit D12 — same three types; others re-ask/refuse)
  → push → PR ✅
```

`approve_with_conditions` proceeds exactly like `approve` (records its conditions, nothing verifies
them); `kill` closes the subject for good, same as `reject`, with no regeneration; only `recycle`
consumes the reason — see task 02 (unit D12, ADR 0102 §2) for what it re-runs. `hold` is the only
verb that does not leave `pending` — it is drawn looping back onto it because that is exactly what it
does: nothing resolves, the row just carries a recorded verb from now on.

**There is no `expired`, `cancelled`, `delegated`, or `superseded` state on `status` itself** — a
recycled packet becomes `superseded` (unit D10's `packets` table), not the approval row. A `repo_handoff` whose repo a level-1 decision drops becomes `withdrawn` instead, with the reason recorded on the packet ([ADR 0177](../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) §4, [ADR 0178](../decisions/0178-a-withdrawn-packet-records-why-and-no-longer-blocks-a-re-cut-hand-off.md)); `superseded` still means a replacement exists. `pending` is
otherwise absorbing until a human acts.

**A gate opens when its turn comes (spec phase-b/57, [ADR 0185](../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)).** On a request with a stored sign-off order, a persona gate's `pending` row is created only once the earlier steps have resolved — before that there is no row at all, so nothing can show or resolve it early. Requests that predate the order open every gate at once, as before. The order has a **step zero**: the level-1 scope decision is not decidable until the `open-dossier` pass has landed. **Since spec phase-b/82 ([ADR 0220](../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md)), the turn is a stage, not a person:** every required signer of the first unpassed stage has a `pending` row at once and signs in any order; a later stage's rows appear only once it is live. An answered question about an already-signed stage re-opens the sign-offs a model pass picks (fail-closed: all of them).

## Gate types — built and needed

| Type | Persona | Payload | Approving does | Status |
|---|---|---|---|---|
| `code_correction_patch` | Developer | patch diff + resume args | Applies, tests, pushes, opens PR, chains the next gate | ✅ |
| `code_correction_pr` | Developer / Tech Lead | `pr_url` | — | **retired** (ADR 0180): no producer; a legacy pending row is resolved by an org admin |
| `level_1_decision` | Architect / Product Manager / Tech Lead (any ONE — not multi-signature; org admin substitutes) | opened at request submission, not by the job ([ADR 0182](../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)); the level-1 dispatch (blocks/seams/repos/sections touched) + the computed required-persona set + (unit D15, ADR 0104 §3/§5) the requester's `request_text`, `work_kind`, `requested_by` | Writes the `predicted` touch set, cuts the per-repo hand-offs, ratifies the persona set (may edit it) and the kind (may correct it — never re-runs the LLM pass, ADR 0015), opens the ratified persona gates | ✅ (unit D8/D10/D15, [ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2/§3, [ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md), [ADR 0104](../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §5) — the requester may not resolve their own request, even as an admin substitute Decided on the request page, never from the Inbox card ([ADR 0184](../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2) — the Inbox approve skipped the ratification, so it is gone. |
| `feature_scope` | Business Stakeholder | — (dossier ratification, no payload) | phase-d/06 only: ratifies dossier section 01 at open, then the closing go/no-go once every other section is ratified **and every live hand-off's `feature_build_pr` merge gate has a recorded decision** (approved or rejected; `hold`, never-built, failed-build and pending-`ui_review` repos keep it waiting). The hold has **no waiver** — the exits are a recorded decision, a level-1 re-cut that withdraws the repo, or killing the dossier ([ADR 0179](../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md)). It is a precondition on when the second stop opens, not a third touchpoint | ✅ (dossier flow only) |
| `planning_question` | Product Manager / Domain Expert (whichever the question is tagged for; falls back to a level-1-eligible signer, then an org-admin substitute) | the questions for that persona, the round number, and the replay argv — all on `patch_data`. Each question may additionally carry an **optional `options` key** (unit A7, ADR 0114 §4, VD9): a list of `{text, recommended}`, at most one `recommended: true`, never preselected — the SPA renders each as a control that fills that question's answer box, and the reviewer still composes/edits the answer | The answers ride on `approve` (**422 without them, unchanged by A7**); when the **last** pending `planning_question` on the run resolves, planning is re-enqueued with `--clarifying-answers`. `reject`'s reason becomes the answer of record and planning re-runs with it; `kill` abandons the run; **`recycle` is refused (422, unchanged by A7)** — re-running the producer with no new input just re-asks | ✅ **built** — unit D16, 2026-09-08, [ADR 0108](../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md), spec [phase-d/25](../constitution/specs/phase-d/25-the-clarifying-question-is-a-routed-gate/spec-plan.md). Conditional (opens only when the agent asks) and dossier-scoped, so no third mandatory stop. Approving causes a re-invoked planning job (rule 3); rejecting re-runs planning with the reason as the answer of record (rule 5). The *"needs a payload column"* note below is answered: `patch_data` carries it, no migration. **Answer options added** — unit A7, 2026-09-12, [ADR 0114](../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) §4, spec [phase-3/07](../constitution/specs/phase-3/07-plain-language-layer-and-agent-proposed-options/spec-plan.md); no migration, no route, no payload-shape change to the resolve contract |
| `feature_spec` | Product Manager | — (dossier ratification, no payload) | phase-d/06 only: ratifies dossier section 03 | ✅ (dossier flow only) |
| `test_coverage` | QA / Test Owner | — (dossier ratification, no payload) | phase-d/06 only: ratifies dossier section 10, created once a prior Feature Build run's evidence is found for the PR | ✅ (dossier flow only) |
| `ux_intent` | UX Designer | — (section-less dossier ratification, no payload) | Dossier flow only: the UX Designer's sign-off on a feature's UX intent. Opened on level-1 approval, and only when `ux_designer` is in the ratified persona set (unit D10 / [ADR 0100](../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1, VD13). Consumed at build as a signed `ux_intent` **packet** when `--dossier-id` is given ([ADR 0103](../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §4) | ✅ (dossier flow only) |
| `ui_review` | UX Designer (assigned from `dossiers.claims_json`; org-admin tier-1b substitute) | the PR url and the matched UI paths, on `patch_data` | A **produced-diff** gate, distinct from `ux_intent`'s intent sign-off (that one is a packet admitted *before* the build runs). Opened by `cmd_build` after the draft PR when **both** `ux_designer` is ratified **and** the diff is UI-touching by the frozen rule; the build returns non-zero and creates **no** `feature_build_pr`, naming the draft PR + the owed persona. **Approving** (`_approve_ui_review`) creates the `feature_build_pr` merge gate on the same run and PR url; **rejecting / killing** creates none, leaves the PR draft, and posts the reason to the PR as an ADR 0013 blocking comment (the one generic poster, reused). `recycle` is refused (422 — no independently re-invokable producer for the held diff) | ✅ **built** — unit D17, [ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §3/§4, spec [phase-d/26](../constitution/specs/phase-d/26-ui-review-and-security-compliance-gates/spec-plan.md) `tasks/02`+`tasks/03`, 2026-09-08. The classification mechanism this row flagged as its blocker is the **frozen, deterministic, over-inclusive** constant `agent_core.ui_touching` (UI suffixes + conventional UI directory segments) — never inferred (ADR 0109 §5). No packet type, no migration. Conditional on both the ratified set and file paths, so no third mandatory stop |
| `security_review` | Security / Compliance | — (section-less dossier ratification, no payload) | Ratifies the feature's **non-negotiable constraints**. Opened on level-1 approval, only when `security_compliance` is in the ratified persona set — `ux_intent`'s shape exactly. Ratifies no arc42 section: dossier sections are `01/03/10/11/12`, and 02/07/08 are product-scoped *baseline* sections. **Approving** resolves the gate and, once it was the last pending persona gate, `_maybe_open_closing_gate` opens the closing go/no-go; **rejecting** records the constraints do not hold and opens no closing gate (the `_reject_dossier_gate` path `ux_intent` already uses). It holds the dossier close while pending — verified both ways | ✅ **built** — unit D17, [ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §1, spec [phase-d/26](../constitution/specs/phase-d/26-ui-review-and-security-compliance-gates/spec-plan.md) `tasks/01`, 2026-09-08. `RATIFIED_PERSONA_APPROVAL_GATE`'s first new entry since D10. Baseline-section (02/07/08) signing rights remain a **named deferral** (ADR 0109 §2) |
| `platform_rollout` | Platform Admin | prompt/template/eval diff | Promotes across tenants — **separate auth boundary** | ⬜ |
| `seam_change` | the seam's `owner_persona` | proposal + consumer list w/ evidence + human-ticked `breaks_existing_callers` (never computed, ADR 0093 §1) | Applies the change to `product_seams`/`seam_consumers`, re-derives §05 (bumps its version, stales its signer via D3's unmodified path), and — if ticked — has already notified every consuming connection at open time and re-notifies that it landed | ✅ (unit D8, [ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4) |
| `drift_check` | whoever signed the affected section | `{arc42_section, predicted, actual}` touch sets | Records the human's classification — approve = `fine` (no miss), reject = `something_wrong` (a miss, reason = the note). Writes no section text; the code already won the text | ⛔ no longer opened ([ADR 0250](../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md), 2026-10-03). Old rows stay readable and answerable; pending ones were withdrawn (`withdrawn`/`stale`) by migration `0070` |

`feature_scope`/`feature_spec`/`test_coverage`/`ux_intent` are now built, but **only for the Feature
Dossier ratification flow** — a plain status-flip gate on a `dossiers` row, no `payload` column, no
resume-a-pipeline behavior (unlike `code_correction_patch`). Their originally-scoped meaning here
("Unblocks Feature Planning" / "Unblocks Feature Build" / "Unblocks merge approval" on the general
six-agent loop, outside a dossier) is **still ⬜** — building that is a separate decision, per
[ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)'s
own scoping.

## Rules for adding a gate

1. **Add the row to [hitl-decision-model.md](hitl-decision-model.md) before writing code** — stage,
   decision, persona, screen.
2. **Name the persona.** Per ADR 0003 this is required, not implied.
3. **It is a pause with a resume.** Define what approving *causes*, not just what it records.
4. **New `type` value, same table, same screen shape.** If a gate seems to need a new subsystem, the
   design is probably wrong — see [../architecture/08-crosscutting-concepts.md](../architecture/08-crosscutting-concepts.md).
5. **Define the reject path too.** Scenario G in [../architecture/06-runtime-view.md](../architecture/06-runtime-view.md)
   exists because this was skipped for the first two gates.
6. **The card shows what is signed.** A new gate type ships with its card, and the card renders the
   artifact its decision ratifies or causes, from data already stored — never a bare title, never a
   Sign button beside a badge. Rendering is presentation only: the stored artifact is what is signed
   ([ADR 0113](../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
   §1/§2; decided 2026-09-11, unit S7, spec
   [phase-b/37](../constitution/specs/phase-b/37-the-signer-sees-what-they-sign/spec-plan.md) —
   **built 2026-09-11**: `cloud_change`, the packet Sign control, a first `section_ratification`, a
   superseding `section_ratification`'s delta-then-text and the dossier `feature_spec` gate all render
   the artifact they ask a person to sign).
7. **A new gate ships only with its row in ADR 0212 §1's table.** That table names every gate's
   artifact, its producer, and where its plain layer comes from
   ([ADR 0212](../decisions/0212-a-sign-off-shows-what-that-gate-decides-in-the-words-of-its-owner-a-gate-with-nothing-to-show-cannot-be-approved.md)
   §1; decided 2026-09-25, unit U24–U30, spec
   [phase-b/73](../constitution/specs/phase-b/73-signers-see-what-they-decide/spec-plan.md)) —
   rule 6 says the card renders the artifact; this rule says the artifact, its producer and its
   plain-language source are decided and recorded *before* the card is written, not discovered while
   writing it. A gate with no row in that table has not had this rule applied.

## Open questions

Product decisions, not implementation gaps. Each one changes what gets built.

| # | Question | Why it matters |
|---|---|---|
| 1 | ~~Should a rejection push a comment to the PR the way an approval does?~~ **Resolved 2026-08-22, see [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md): yes, as a blocking comment.** | Today a PR-side reader cannot tell a rejected patch from one nobody looked at |
| 2 | Should rejecting mark the **run** failed, or leave it succeeded-but-declined? | Determines whether dashboard stats count rejections as failures |
| 3 | Should a rejection reason regenerate a revised artifact? | The difference between a gate and a conversation — and the reason `supersedes` doesn't exist yet |
| 4 | May one persona approve on another's behalf, and is that recorded? | Realistic teams delegate; an audit trail that hides it is worse than none |
| 5 | Do approvals expire, and what happens on expiry — escalate, or fail closed? | Blocks the notification SLA in [../architecture/10-quality-requirements.md](../architecture/10-quality-requirements.md) Q26 |
| 6 | Do sequential gates (spec → build → QA → UX → merge) run in series or parallel? | Five serial human gates on one feature may be unusable in practice |
| 7 | Can a gate be waived per-repo, and who may waive it? | Small teams will not staff eight personas |

Questions 3, 4, 6 and 7 are the near-term half of
[vision/open-questions.md](../vision/open-questions.md) #16 (blocking-edge budget and deadlock rule).
Q3 (gate vs. conversation), Q4 (delegation), Q6 (serial gates), and Q7 (waivers for small teams) are
the same problem asked of an approval queue that #16 asks of a document graph — **they should get one
answer, not two.** Likewise, the "What the schema does not have" table above (`persona`, `decided_by`,
`assigned_to`, `expires_at`, `payload`/`thread`, `supersedes`) is, field for field, what the long-term
model in [vision/spec-ontology.md](../vision/spec-ontology.md) needs — arrived at here from below, by
building the inbox and hitting its limits. (`assigned_to` was the first of these to land — revision
`0015`, [phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md), scoped
to the three dossier gate types.)

Question 6 is the one most likely to invalidate the current design: the model in
[hitl-decision-model.md](hitl-decision-model.md) is drawn as a serial chain, and no journey in
[journeys.md](journeys.md) has yet been walked with real wall-clock time attached to it.
