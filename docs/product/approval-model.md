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
| `type` | TEXT | The gate — `code_correction_patch`, `code_correction_pr`, plus phase-d/06's `feature_scope`/`feature_spec`/`test_coverage` | **The extension point.** A new persona gate is a new value here. |
| `status` | TEXT | `pending` \| `approved` \| `rejected` | Default `pending` |
| `pr_url` | TEXT | Set for PR-merge gates | |
| `reason` | TEXT | Free text, set on reject | |
| `patch_data` | TEXT | JSON: everything needed to **resume** the apply/test/push/PR flow — and, on an auto-resolved dossier gate (phase-b/17 unit S6 / [ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)), the recommendation payload `{auto: true, enabled_by, model, verdict, rationale, recommended_at}` | This is what makes approval a control action. Auto vs substitute vs individual is read from `patch_data.auto`, not a column |
| `created_at` | TEXT | | |
| `resolved_at` | TEXT | | |
| `resolved_by` | TEXT | *Who* resolved it (added revision `0005`, phase-d/03 D6) | Free text or a `users.id` — no hard FK |
| `persona` | TEXT | *Which persona this gate is for* (added revision `0007`, [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) | `NULL` except on `code_correction_pr` (`tech_lead`) and the three dossier gate types below |
| `assigned_to` | TEXT | *Which person this gate is assigned to* (added revision `0015`, [phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md) unit S2 / [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)) — resolved from `dossiers.claims_json`, backfilled on admin assignment (`POST /api/dossiers/{id}/assignments`, phase-b/15 unit S3 / [ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)) | `NULL` except on `feature_scope`/`feature_spec`/`test_coverage`; `GET /api/approvals?assigned_to=me` filters on it. A dossier gate is resolved by the assignee **or** an org admin (tier-1b substitute, [ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5); a substitution is inferred (`resolved_by` is an admin and ≠ `assigned_to`), not stored. **Tier 3 (phase-b/17 unit S6 / [ADR 0053](../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)):** an admin may turn one of these three personas to *auto* for one dossier (`dossier_persona_delegations` row); the `auto-persona-decision` job then resolves the gate from a model recommendation through the normal `approve_approval`/`reject_approval` path, `resolved_by` = the enabling admin |

### What the schema does not have

This list is the gap between [ADR 0003](../decisions/0003-persona-based-approval-routing.md) and the
database:

| Missing field | Consequence today | Needed for |
|---|---|---|
| **`expires_at`** | An approval can sit pending forever with no escalation | Notification SLA (Q26) |
| **`payload` / `thread`** | Only patches have structured data; a spec, question, or UI diff has nowhere to live | Rows 1–6 |
| ~~queue-age / urgency~~ | **Closed (phase-b/27 unit S5 / [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) amendment):** `GET /api/approvals` derives `age_days` from `created_at` (no stored column); `urgency_raised_by｜urgency_reason｜urgency_raised_at` (revision `0022`) record a stakeholder other than the assignee flagging a pending item urgent *with a reason* — `POST /api/approvals/{id}/urgency`, `400` no reason, `403` self-raise, `409` resolved. No self-declared priority; no LLM in this path | — |
| **`supersedes`** | A revised patch cannot be linked to the one it replaces | Iteration after reject |

`persona` is now **built**, scoped to phase-d/06's dossier flow plus the pre-existing
`code_correction_pr` escalation (ADR 0022 — narrows root decision R3 for this flow only; every other
route stays role-free). `decided_by` was **not** added as a separate column: the existing
`resolved_by` (added by spec 03, revision `0005`) already records *who* resolved any gate, including
the four persona-labeled ones — a second column recording the same fact would have been redundant
(phase-d/06 task 02 Before-you-start #2).

## State machine

```
                   agent produces something consequential
                                  │
                                  ▼
                            ┌───────────┐
                            │  pending  │◀──── notify_approval_created() → Slack ✅
                            └─────┬─────┘
                    approve ┌─────┴─────┐ reject
                            ▼           ▼
                    ┌───────────┐  ┌───────────┐
                    │ approved  │  │ rejected  │
                    └─────┬─────┘  └─────┬─────┘
                          │              │
        ┌─────────────────┤              ├──▶ reason persisted             ✅
        │                 │              ├──▶ pipeline stops (nothing applied) ✅
        ▼                 ▼              ├──▶ run status unchanged          ⚠️
  RESUME EXECUTION   push to PR          ├──▶ no PR write-back              ⬜ (decided, ADR 0013)
  (patch gate):      (comment/check/     ├──▶ no regeneration from reason   ⬜
  apply → sandbox    draft→ready) ⚠️     └──▶ no consumer of the reason     ⬜
  → push → PR ✅
        │
        └──▶ chains a follow-on `code_correction_pr` approval ✅
```

**There is no `expired`, `cancelled`, `delegated`, or `superseded` state.** `pending` is absorbing
until a human acts.

## Gate types — built and needed

| Type | Persona | Payload | Approving does | Status |
|---|---|---|---|---|
| `code_correction_patch` | Developer | patch diff + resume args | Applies, tests, pushes, opens PR, chains the next gate | ✅ |
| `code_correction_pr` | Developer / Tech Lead | `pr_url` | `gh pr merge` | ✅ |
| `feature_scope` | Business Stakeholder | — (dossier ratification, no payload) | phase-d/06 only: ratifies dossier section 01 at open, then the closing go/no-go once every other section is ratified | ✅ (dossier flow only) |
| `planning_question` | Product Manager / Domain Expert | question text + context excerpt | Feeds the answer back into planning | ⬜ |
| `feature_spec` | Product Manager | — (dossier ratification, no payload) | phase-d/06 only: ratifies dossier section 03 | ✅ (dossier flow only) |
| `test_coverage` | QA / Test Owner | — (dossier ratification, no payload) | phase-d/06 only: ratifies dossier section 10, created once a prior Feature Build run's evidence is found for the PR | ✅ (dossier flow only) |
| `ui_review` | UX Designer | rendered/annotated UI diff | Unblocks merge approval | ⬜ |
| `platform_rollout` | Platform Admin | prompt/template/eval diff | Promotes across tenants — **separate auth boundary** | ⬜ |
| `seam_change` | the seam's `owner_persona` | proposal + consumer list w/ evidence + human-ticked `breaks_existing_callers` (never computed, ADR 0093 §1) | Applies the change to `product_seams`/`seam_consumers`, re-derives §05 (bumps its version, stales its signer via D3's unmodified path), and — if ticked — has already notified every consuming connection at open time and re-notifies that it landed | ✅ (unit D8, [ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4) |
| `drift_check` | whoever signed the affected section | `{arc42_section, predicted, actual}` touch sets | Records the human's classification — approve = `fine` (no miss), reject = `something_wrong` (a miss, reason = the note). Writes no section text; the code already won the text | ✅ (unit D8, ADR 0094 §6 — conditional, opened only on `actual ≠ predicted`, so not a third mandatory touchpoint per §7) |

`feature_scope`/`feature_spec`/`test_coverage` are now built, but **only for phase-d/06's Feature
Dossier ratification flow** — a plain status-flip gate on a `dossiers` row, no `payload` column, no
resume-a-pipeline behavior (unlike `code_correction_patch`). Their originally-scoped meaning here
("Unblocks Feature Planning" / "Unblocks Feature Build" / "Unblocks merge approval" on the general
six-agent loop, outside a dossier) is **still ⬜** — building that is a separate decision, per
[ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)'s
own scoping. `planning_question` remains ⬜ and would still need a payload column + screen: the
agent-side data already exists in `ContextBus`. `ui_review` needs a classification mechanism first —
nothing today marks a diff as UI-touching.

## Rules for adding a gate

1. **Add the row to [hitl-decision-model.md](hitl-decision-model.md) before writing code** — stage,
   decision, persona, screen.
2. **Name the persona.** Per ADR 0003 this is required, not implied.
3. **It is a pause with a resume.** Define what approving *causes*, not just what it records.
4. **New `type` value, same table, same screen shape.** If a gate seems to need a new subsystem, the
   design is probably wrong — see [../architecture/08-crosscutting-concepts.md](../architecture/08-crosscutting-concepts.md).
5. **Define the reject path too.** Scenario G in [../architecture/06-runtime-view.md](../architecture/06-runtime-view.md)
   exists because this was skipped for the first two gates.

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
