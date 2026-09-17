# Persona workflow review — what the code actually does, after R19

**Date:** 2026-09-18 · **Mode:** review. The review itself changed nothing; the regressions and code
findings below (R0, R1, F2–F5) were then fixed in a follow-on `/tech-change` lane, same day —
that work is recorded in [docs/status/deployment.md](docs/status/deployment.md), not here. No tests
added (K7), no commit (K8), no branch (N18). Findings **F1, F1a, F1b, F6 and F7 remain open**; R0/R1 and F2–F5 are fixed.
**Trigger:** R19 implementation landed (`d6a850c`). Question asked: review the whole code workflow as
it runs on personas, and how "feature development" and the other work labels are implemented in
actual code.
**Method:** every claim below was traced in this session's working tree and carries a `file:line`
anchor. Exhaustive greps are shown with their exact command so the negative claims can be re-run.
**Prior reports not re-derived:** `plugin-app-integration-audit-report.md`,
`deployment-model-workflow-audit-report.md`, `docs-workflow-review-report.md`.

---

## 1. The persona layer, as built

One authored roster — `agent_monitoring/personas.py` — with nine personas:
`business_stakeholder`, `product_manager`, `domain_expert`, `tech_lead`, `qa_test_owner`,
`architect`, `ux_designer`, `sre_ops`, `security_compliance`. Eight are `scope="dossier"`,
`sre_ops` is `scope="org"`.

Everything downstream derives from that one file, which is the thing D15 fixed:

| Derived list | Where | What it is |
|---|---|---|
| `DOSSIER_PERSONAS` | `agent_monitoring/api/_helpers.py:1291` | the eight dossier-scoped keys |
| `ALLOWED_ORG_PERSONAS` | `_helpers.py:1543` | `sre_ops, tech_lead, product_manager, architect` — the four that get an `org_personas` slot |
| `REQUIRED_PERSONA_VOCABULARY` | `agent_core/agents/product_understanding.py:30` | all nine — what the staffing LLM may return |
| `persona_packet_type_map()` | `_helpers.py:1365` | persona → packet type, derived from the frozen `PACKET_TYPES` registry |

Two assignment planes, and the order between them matters:

1. **dossier `claims_json`** — `{persona: user_id}`, admin-assigned (ADR 0050).
2. **`org_personas`** — the org-wide slot, for the four in `ALLOWED_ORG_PERSONAS`.

`_require_persona_or_admin` (`_helpers.py:1588`) resolves in exactly that order: dossier claim if a
dossier exists → org slot → the approval's own `assigned_to` (untagged gates only) → org admin →
`403`.

### 1.1 What R19 added

- **`GATE_OWNER_PERSONA`** (`_helpers.py:1549`) gives a fixed owner to the eight gate types that
  previously had **no approver check at all**: `feature_spec_build`, `feature_build_pr`,
  `code_correction_pr`, `code_correction_patch`, `policy_guardrail`, `policy_guardrail_pr`,
  `pr_review` → `tech_lead`; `profile_ratification` → `product_manager`.
- **`_gate_has_own_check`** (`_helpers.py:1627`) leaves the gates that already checked their approver
  alone — the five `DOSSIER_GATE_TYPES`, `level_1_decision`, `ui_review`, `cloud_change`,
  `seam_change`, `drift_check`, and the `sre_ops` cases.
- **`require_cookie_decider`** (`_helpers.py:4571`) — a decision needs a signed-in browser session; a
  PAT is `403`. Applied to **eight** routes: approve, reject, decision, level-1, packet sign, packet
  absent, section ratify, baseline section ratification.
- **`_require_not_requester`** (`_helpers.py:1520`) — the person who raised the request cannot resolve
  its own level-1, and an admin acting as substitute is still refused if they are the requester.
- **`_require_packet_owner`** (`_helpers.py:1647`) — drafting/signing a packet is its producer
  persona's step; agent-produced `feature_spec` belongs to the Tech Lead.

This is coherent. The ordering (dossier claim beats org slot) and the admin-as-substitute fallback are
consistent across all three entry points, and the one enforcement function is shared rather than
copied.

---

## 2. The workflow, end to end, as it actually runs

```
  raise request            POST /api/orgs/{org}/repos/{repo}/dossiers        _app.py:4085
    · any org member (membership, not admin)
    · request_text + work_kind REQUIRED, pr_url optional
    · work_kind validated against WORK_KINDS (9 values) → 422
    · creates dossier + session, enqueues job `open-dossier`
        ↓
  open-dossier job         agent_core/cli/dossier.py  (ephemeral clone)
    · Product Understanding → Change Impact → Incident Learning
    · compute_required_personas()  product_understanding.py:380
        class-A LLM, DOCUMENTS ONLY (product profile, mirrored docs, repo profile,
        work_kind seed, request_text). Reads no codebase map, no file path.
        Stores the PROPOSED set. Opens nothing.
        ↓
  level-1 gate             POST /api/dossiers/{id}/level-1                   _app.py:4310
    · ALWAYS opened — no confidence branch, no auto-approve
    · signer: product_manager (LEVEL_1_ELIGIBLE_PERSONAS) or org admin substitute
    · refused if the signer is the requester
    · cookie only — a PAT gets 403
        ↓  approve  (_approve_level_1_decision, _helpers.py:3489)
    · writes `predicted` dossier_touches
    · cuts one signed `repo_handoff` packet per repo, stamped with the §05 version
    · enqueues one `level-2` job per NEWLY cut hand-off
    · ratifies the persona set → opens the persona gates
    · flips §03 to ratified (the PM's feature_spec gate is gone — ADR 0151 §1)
        ↓
  persona gates            _open_ratified_persona_gates, _helpers.py:3421
      business_stakeholder → feature_scope    (§01)
      qa_test_owner        → test_coverage    (§10)
      ux_designer          → ux_intent        (no section)
      security_compliance  → security_review  (no section)
      tech_lead            → §11 status flip, no approvals row
      domain_expert        → §12 status flip, no approvals row
    · a persona NOT in the ratified set has its section marked `not_required`
    · covered personas (business_stakeholder, qa_test_owner) may be auto-delegated
        ↓
  plan                     agent-cli plan --dossier-id                       plan_build.py:124
    · require_admitted_packet(feature_intent) + _admit_ratified_set — FAIL CLOSED
    · check_plan_submission() runs BEFORE any LLM client is built (R19) — a non-owner
      never spends a model call
    · one write path, submit_plan() (plan_submissions.py:114):
        questions → one `planning_question` gate per target persona
        plan      → `feature_spec` packet (draft) + `feature_spec_build` approval,
                    assigned to the dossier's tech_lead claim → org tech_lead slot →
                    earliest admin (flagged `assignee_is_substitute`)
        ↓
  mark ready               Tech Lead, cookie only
        ↓
  pick up work             GET /api/runtime/ready-work                 plan_submissions.py:251
    · ready / sent_back / fix_ready / waiting_on_questions, scoped to the slots you hold
        ↓
  build                    agent-cli build --packet-id                       plan_build.py:682
    · require_admitted_packet(feature_spec) — unconditional, fail closed
    · produces the diff, opens a DRAFT PR
    · drafts an unsigned `test_plan` packet if qa_test_owner is ratified
    · merge gate is blocked until: the `test_plan` is signed, AND
      (if ux_designer ratified AND the diff is UI-touching) the `ui_review` gate is approved
    · approving ui_review is what CREATES `feature_build_pr`         plan_build.py:1010
        ↓
  close → experience_entries → job `compile-skills --work-kind <kind>`
```

Two mandatory human touchpoints (level-1, and the closing go/no-go), plus a conditional persona fan-out
— which is what ADR 0094 §7 says. The gates are genuinely fail-closed: there is no override flag on
`require_admitted_packet`, and no offline path (`native.py:302` refuses without a PAT rather than
falling back).

---

## 3. Findings

### Test signal

```
$ uv sync --extra dev --extra monitoring && uv run pytest -q
4 failed, 669 passed, 12 skipped, 1 warning in 412.16s
FAILED tests/agent_core/test_cli_ticket_writeback.py::test_plan_embeds_ticket_marker_in_task_file
FAILED tests/agent_core/test_cli_ticket_writeback.py::test_plan_write_back_failure_is_non_fatal
FAILED tests/agent_core/test_cli_ticket_writeback.py::test_plan_without_ticket_key_skips_write_back
FAILED tests/agent_monitoring/test_dossier_conditional_persona_gates.py::test_empty_ratified_set_opens_zero_gates_and_reaches_close
```

CLAUDE.md §8's recorded baseline is `669 passed`. The passing count is unchanged, so these four are
**new failures introduced by R19**, not a shifted baseline. Both are real regressions in the workflow
under review, not stale tests — R0 and R1 below.

**Both were fixed the same day** (`/tech-change`, suite back to **673 passed, 12 skipped**); the
write-ups below are kept as the record of what was wrong and why. **F2–F5 were fixed in the same
follow-on lane**; F2 took the NARROW vocabulary by the owner's decision — see the correction under F2.
**F1, F1a, F1b, F6 and F7 remain open**, and F1/F1a/F1b need a product call rather than a fix. See the
2026-09-18 entry in [docs/status/deployment.md](docs/status/deployment.md).

### R0 — `agent-cli plan` without `--dossier-id` is broken end to end *(regression, blocking)* — **FIXED 2026-09-18**

```
Error: could not submit the plan: NOT NULL constraint failed: packets.subject_id
```

`_subject()` (`plan_submissions.py:24`) reads the subject from the **body**: `dossier_id` if present,
else `("run", body.get("run_id"))`. But `_run_feature_planning` never puts a `run_id` in
`submission_body` — it sets `dossier_id` only, and only when `subject_type == "dossier"`
(`plan_build.py:513-515`). `submit_plan`'s separate `run_id=` kwarg is used for the *approval*, not
for the subject. So on the run-subject path `subject_id` is `None` and `create_packet` violates
NOT NULL.

It is not just the local path: **`PlanSubmissionRequest` has no `run_id` field at all**
(`_helpers.py:376-392`), so the HTTP route cannot carry one either. Both shapes are broken the same way.

What this kills: every `plan` invocation without `--dossier-id` — the **ticket-ingress path** (`plan`
is in `ALLOWED_HTTP_JOB_ACTIONS` precisely so the ADO/GitHub webhook can enqueue it per ADR 0059), and
every headless or CI plan. R19 made `--dossier-id` effectively mandatory without the CLI saying so.

Fix is small — carry the run id in the body (and add the field to `PlanSubmissionRequest`) so `_subject`
has the one thing it reads. The two sources for the run id are the actual defect.

### R1 — every dossier close now opens a spurious `drift_check` on §03 *(regression, medium)* — **FIXED 2026-09-18**

The failing assertion is `drift == []` on a true dependency bump; an extra pending `drift_check` is
there.

Mechanism, and it is entirely R19's:

1. ADR 0151 §1 removed the PM's `feature_spec` gate and made level-1 approval ratify §03 directly —
   `_approve_level_1_decision` now flips `sections["03"] = "ratified"` **unconditionally**
   (`_helpers.py:3616-3619`).
2. `write_actual_touches` adds `("section", s)` for **every** section whose status is `ratified`
   (`benchmark.py:72-75`).
3. `predicted` sections come only from the `describing_section` of touched blocks and seams
   (`level_1.py:145-152`) — architecture sections. §03 is a dossier section and is essentially never
   predicted.
4. So `diff = predicted ^ actual` always contains `("section","03")`, `_describing_section` returns it
   verbatim for `target_type == "section"` (`benchmark.py:34-35`), and `open_drift_checks` opens a gate.

The result is a **third human touchpoint on every single dossier**, which ADR 0094 §7 says must not
exist unconditionally — and the "drift" it reports is an artifact of R19's own auto-ratification, not
drift. Either exclude the level-1-ratified §03 from `write_actual_touches`, or seed §03 into the
predicted set at level-1 so the two sides agree.

### F1 — the nine work kinds are a label, not a workflow *(the headline of the review as asked)*

`WORK_KINDS` (`_helpers.py:221`) is `feature, enhancement, bug, incident, security, tech_debt, hotfix,
compliance, other`. Exhaustively, across the whole non-test tree:

```
$ grep -rn --include=*.py --include=*.ts --include=*.tsx -E \
    "work_kind\s*==|work_kind\s*in\s|workKind\s*===|WORK_KIND_" . | grep -v node_modules | grep -v ./tests/
agent_core/agents/product_understanding.py:150:    if not work_kind or work_kind == "other":
```

One hit, and it is the *render-as-absent* case, not a branch on a kind. Everything the label does:

1. **Validated at intake** — `422` if outside the vocabulary (`_app.py:4100`).
2. **A prompt seed** into `compute_required_personas` — and `WORK_KINDS`' own comment is explicit that
   this is deliberate: *"A vocabulary, and nothing else… no dict here maps a kind to a persona, a gate
   or a stage"* (`_helpers.py:217`), and VD3 says the prompt is told what a kind *is*, never what each
   kind *implies*.
3. **Correctable by the PM at level-1**, written straight back to `dossiers.work_kind`
   (`_record_work_kind_correction`, `_helpers.py:1434`).
4. **Displayed** on the Dossier page.
5. **Partitions compiled skills** — `experience_entries` → `learned:<work_kind>` wiki page
   (`agent_core/cli/skills.py:78`). This is the only non-LLM behavioural difference between kinds.
6. **Deliberately excluded from the runtime context** — `runtime_context.py:48`, ADR 0107 §4.

So `hotfix`, `incident`, `compliance` and `feature` run the byte-identical chain in §2: the same
always-opened level-1 gate, the same persona fan-out, the same plan → Tech Lead → build → ui_review →
PR. The only thing that can differ is which personas the LLM happens to propose, and even that is
advisory — the signer edits the set by hand.

**This is exactly the gap `docs-workflow-review-report.md` described as "Pattern B".** That report
states the intent as *"work happens against it under different labels… each running its own steps,
gates and personas."* Not built. Nothing here is broken, but the label currently buys the product
almost nothing, and the docs read as though it buys a workflow.

Two concrete consequences worth deciding on:

- **F1a — a `bug` dossier cannot reach Code Correction.** `--dossier-id` exists on `open-dossier`,
  `plan`, `build`, `context`, `plan-context`, `admit-packet`, `submit-plan`, `report-run` and
  `auto-persona-decision` (`agent_core/cli/_main.py`, nine occurrences) — and **not** on `correct`.
  The one agent purpose-built for bug-shaped work is unreachable from the work-request flow; a `bug`
  goes through Feature Planning and Feature Build like a feature.
- **F1b — there is no expedited path for `hotfix` or `incident`.** The level-1 gate is always opened
  and never self-answers by construction, and every ratified persona gate stands. That is right for a
  feature and questionable for a production incident.

### F2 — the ratified persona set is filtered inconsistently *(correctness, medium)* — **FIXED 2026-09-18**

In `_approve_level_1_decision` (`_helpers.py:3588-3593`):

- signer **edited** the set → filtered to `set(RATIFIED_PERSONA_APPROVAL_GATE) |
  set(RATIFIED_PERSONA_SECTION_FLIP)` — six personas.
- signer **left it alone** (`ratified_personas is None`) → `_proposed_persona_keys(dossier)` is stored
  **unfiltered**, and the LLM's vocabulary is all **nine**.

So `architect`, `product_manager` and `sre_ops` can end up in the stored ratified set, and whether
they survive depends on whether the signer happened to touch the checkbox list. The two paths should
agree.

> **Correction (made while fixing this, 2026-09-18).** The first version of this finding called all
> three "a silent no-op". That is wrong for two of them: `persona_packet_type_map()` is keyed on
> `DOSSIER_PERSONAS | ALLOWED_ORG_PERSONAS`, and the frozen registry has
> **`architect` → `repo_handoff`** and **`sre_ops` → `deployment_view`**. Both therefore add a required
> type to `_admit_ratified_set`'s Step-0 loop at `plan`/`build`. So the *edited* path — the one that
> filters — was the one silently weakening the admission boundary, not the default path. Only
> `product_manager` is a true no-op (no gate, no section, no packet type).
>
> **Resolved narrow, by the owner's decision.** Both paths now use `_helpers.ratifiable_personas()` =
> gate ∪ section-flip — the same six the SPA's level-1 list offers. The wider vocabulary was rejected
> because `repo_handoff` is cut and signed by `_approve_level_1_decision` itself (a check that
> satisfies itself), while `deployment_view` needs an Infrastructure cloud audit and would block
> `plan`/`build` until one ran or a human declared the packet absent — and no screen offers either
> persona today. **An Architect sign-off that actually audits architecture is a separate unit**, not a
> side effect of this vocabulary.

### F3 — the Dossier page cannot show whether UX or Security signed *(traceability, medium)* — **FIXED 2026-09-18**

`Dossier.tsx:88-100` renders exactly five section rows, and `findGateApproval` matches gates **by
section key only** (`Dossier.tsx:128`). `ux_intent`, `security_review` and `ui_review` have no arc42
section by design (ADR 0109 §2), so they appear only in the Approvals location
(`Approvals.tsx:108-114`) — `grep -rn "ux_intent|security_review|ui_review" frontend/src/` confirms no
Dossier reference. A PM looking at the dossier sees an incomplete picture of its own ratified set.

### F4 — the VS Code extension's approve/reject is now dead *(medium)* — **FIXED 2026-09-18**

`vscode_extension/src/apiClient.ts:25` sends `Authorization: Bearer <PAT>`; `:67` and `:71` POST to
`/api/approvals/{id}/approve` and `/reject`, both of which now carry `require_cookie_decider`. Every
call is a guaranteed `403`. The comment at `:65` still explains why no CSRF token is needed for a
bearer PAT — written before ADR 0151 §4. Either route the extension to the browser or remove the two
methods; leaving them is a 403 a user will hit.

### F5 — `ready_work` full-scans runs inside a per-approval loop *(efficiency, medium)* — **FIXED 2026-09-18**

`plan_submissions.py:311` calls `db.list_runs(conn, org_id, limit=100000)` **inside** the loop over
every approval in the org — O(approvals × runs) full table reads on a route the runtime polls. Hoist
the run lookup out of the loop (one scan, indexed by `packet_id`). Related, smaller:
`_find_feature_spec_build_approval` (`:31`) re-scans all approvals per call and parses every
`patch_data`.

### F6 — the drafting-persona check is environment-shaped *(low)*

`plan_build.py:382`: `pat = None if AGENT_PLATFORM_HOSTED_WORKER == "1" else AGENT_PLATFORM_PAT`. With
no PAT, `_run_feature_planning` writes through `submit_plan(identity=None)`, which skips
`_require_packet_owner` entirely. That is ADR 0151 §3's intent (an automatic trigger is not a person
drafting), and on a developer machine it only writes the local SQLite, so this is not a hosted
privilege escalation. But "who may draft" is currently enforced by the presence of an env var rather
than by the store, and the marker is a plain env var a developer can set. Worth a line in the ADR at
minimum.

### F7 — nothing starts planning *(low, probably intentional — confirm)*

Level-1 approval enqueues one `level-2` job per hand-off (`_helpers.py:3570`) and nothing else.
`grep -rn "createJob|/api/jobs" frontend/src/api.ts` returns nothing — the SPA never posts a job. So
after level-1 the chain stops until a human runs `agent-cli plan --dossier-id` in Claude Code, or a
ticket webhook enqueues `plan` through `ALLOWED_HTTP_JOB_ACTIONS` (`_helpers.py:98`). Consistent with
ADR 0149, but it means the app has no "start planning" action and the hand-off between the two halves
is a human remembering to switch tools.

---

## 4. What is not wrong

Worth saying, because these are the parts that usually rot:

- **One authored persona roster, and it is genuinely the only one.** D15's collapse of four
  disagreeing lists held — every derived list traces back to `personas.py`.
- **One write path for a plan.** `submit_plan` is called by both the HTTP route and the CLI; the
  "never two copies" claim in its docstring is true in the code.
- **Fail-closed admission has no override.** No flag, no offline fallback, and the refusal text names
  the four parts.
- **Separation of duties is real.** The requester cannot resolve their own level-1, including as an
  admin substitute.
- **The `ui_review` → `feature_build_pr` ordering is right.** The merge gate does not exist until the
  UX gate is approved, rather than existing-and-blocked.

---

## 5. Unverified

- Nothing in §2 was exercised against a running deployment this session — the trace is static. R0 and
  R1 are the exception: both were reproduced by the suite and then traced to their cause in source.
- The auto-persona delegation path (`cmd_auto_persona_decision`) calls `approve_approval` directly
  rather than through the route, so `require_cookie_decider` does not apply to it and the enabling
  admin passes `_require_gate_owner` on the admin branch. Reasoned from the code, not executed.
- F1a/F1b are gaps in what the labels *do*, not defects against any ADR — ADR 0104 §2 and VD3 say the
  vocabulary is deliberately inert. Whether that is still the intent is a product call, not a code fix.
