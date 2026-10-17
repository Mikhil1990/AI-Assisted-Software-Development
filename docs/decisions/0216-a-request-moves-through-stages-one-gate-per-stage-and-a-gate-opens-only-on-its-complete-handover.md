# 0216. A request moves through stages; there is one gate per stage, and a gate opens only on its complete handover

**Status:** Accepted — owner review 2026-10-18 (later ADRs only add to it, except where noted below). Earlier review history: §1–§2 reviewed and closed for spec S1 2026-09-26; §3–§5 reviewed and closed for spec S2 2026-09-26; §2's Implementation/Release readiness rows reviewed again and closed for spec S5 2026-09-27 (see Review sections below).
**Amended by:** [ADR 0229](0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) (any number of PR links) and [ADR 0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) (the Release readiness row holds no merge decision; the merge ledger is gone).
**Date:** 2026-09-26
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #1, #4–#10, #17, #23
**Would amend:** [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
§1–§2 (one live *step*, ordered by persona → one live *stage*, ordered by stage),
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 (the cap of six packet types — handovers may add types),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 (one owning persona per step → several signers per stage gate, each owning one section).
**Keeps:** ADR 0185 §3 (a not-yet-live gate has no row), §6 (no override), §7 (in-flight requests grandfathered);
[ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 (the admin signs for anyone);
[ADR 0212](0212-a-sign-off-shows-what-that-gate-decides-in-the-words-of-its-owner-a-gate-with-nothing-to-show-cannot-be-approved.md) §3 (nothing to show → cannot approve), widened here;
[ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) (we never deploy).

## Context

The dossier's steps are keyed by persona (`SIGNOFF_STEPS`, `_helpers.py:1422`), and the build
chain (`feature_spec_build`, `ui_review`, `feature_build_pr`, closing) sits outside that sequence,
each opened by its own trigger. There is no single table saying, per step, what document goes in
and what comes out. That is how unit R19 could leave the §03 card looking up a gate type that no
longer opens (`Dossier.tsx:284-294`) and how the Tech Lead's plan approval ended up with no card.
The owner: "instead of persona lets define the state" (#1), "it has to be gate per stage persona
just directs who will answer" (#5), "we need handover based on gates so cannot be compromised" (#6),
"without specs and tasks design is not complete and without actual pr implementation is not
complete … it should be for other gates also" (#23). Input: the owner's reference model,
[reference-sdlc-model.md](../constitution/requests/04-dossier-states-and-question-order/reference-sdlc-model.md) (#4).

## Decision

### 1. Stage is the primary key; persona is an attribute of a stage's gate

A request moves through a fixed vocabulary of stages. Each stage has exactly **one gate**. The
sequence, the cards and the page all read **one** server-side stage table; no surface keeps its own
list (the failure `Dossier.tsx`'s `SECTIONS` and `request_summary`'s `_SECTION_ORDER` show today).

### 2. The stages

| Stage | Gate question | Handover (one document, typed sections) | Must exist before the gate opens | Signers (one section each) | Written by |
|---|---|---|---|---|---|
| Intake | Is the request captured? | request, kind, product, requester, brief, **suggested stage path** | the open-dossier pass finished | none — machine check (#10) | open-dossier job |
| Triage | Do we know what this is and which path it takes? | final kind (requested / suggested / approved), scope & priority, people, repos, stage path | intake handover | PM: kind, people, repos, path · Business Stakeholder: scope & priority (#9) | open-dossier + level-1 |
| Analysis | Do we know what must change and why? | requirements, acceptance criteria, business terms, edge cases, root cause (bug/incident) | requirements **and** acceptance criteria | PM: requirements · Domain Expert: terms | Feature Planning, analysis run |
| Design | Is there an acceptable approach? | technical plan, **spec + task file**, risks, test approach, UX intent, security constraints | spec **and** task file (#23); UX intent / security constraints when those people are attached | Tech Lead: plan & risks · UX · Security | Feature Planning, design run (#8) |
| Implementation | Is the change built? | **the PR**, diff summary, build evidence, UI change | an actual PR (#23); UI evidence when the diff touches UI | Tech Lead: the change · UX: UI (when UI touched) | developer's Claude Code |
| Verification | Does it meet its acceptance criteria? | test plan, results | test plan **and** results | QA | hosted QE job |
| Release readiness | Is it cleared to merge and close? | merge ledger per repo, verification summary, value estimate | every live repo's merge decision recorded | Tech Lead: merge · Business Stakeholder: go/no-go | build chain + rescore |

**Deployment and Monitoring are not stages here** (#5): we never deploy (ADR 0057). Product-level
gates (profile ratification, policy rule, webhook PR review) belong to no request and stay outside.

### 3. A gate opens only on a complete handover, and signs only the handover

"Must exist" is a machine check, not a convention. The gate row is **not created** until every
must-exist section of its handover is present (ADR 0185 §3's absence rule, now conditioned on the
document too). Approve is refused on any section that is empty — ADR 0212 §3 widened from "the
card" to "the section". There is no "complete by clicking" path for any stage.

### 4. Every attached signer signs their own section; the gate moves when all have signed

Each person attached to a stage signs the handover section they own (#7). The gate passes when
**every** required section is signed (#17). The org admin may sign any section (#7, ADR 0045 §5),
attributed as substitute. Sections within one stage may be signed in any order; stages stay strictly
one after another. Send-back on any section parks the stage (ADR 0185 §5 unchanged).

### 5. A handover is one document; existing packets become its sections

Each stage's handover is one versioned document with typed sections. Where a packet already *is*
that content (`feature_intent`, `feature_spec`, `ux_intent`, `test_plan`, `repo_handoff`) it is
reused as the section, not wrapped twice. New section types are added only where nothing exists
(the owner's #7: "we can discuss what that types could be"). Which exact types, and whether the
handover itself is a packet type, is left to this ADR's review — the ADR 0099 cap is lifted for it.

## Rejected alternatives

- **Keep persona as the key and add a documentation table** — the R19 orphan can recur; nothing checks the table.
- **One live step per persona inside a stage (today's model, grouped)** — the owner chose one gate per stage (#5).
- **A single owner per stage who approves, others only answer** — the owner chose "everyone attached signs their subsection" (#7).
- **Nine stages including Deployment and Monitoring** — contradicts ADR 0057; the owner agreed to drop them (#5).
- **A stage closes when its step is clicked** — the owner: without a spec and tasks, design is not complete (#23).

## Review 2026-09-26 — §1–§2 closed for spec S1

Reviewed against source (`SIGNOFF_STEPS`/`DEFAULT_SIGNOFF_ORDER`/`_REQUEST_SECTIONS`
`_helpers.py:1422-1434`, `request_sequence` `_helpers.py:1482`, `SECTIONS`/`featureStages`
`Dossier.tsx:163,2152`) and against the contract's C1/C2. No open question blocks building the
table itself:

- §1 (stage is the key, one table every surface reads) and §2's seven-stage vocabulary, gate
  questions and stage order are decision-complete — they restate the owner's statements verbatim
  and name their rejected alternatives already. **Accepted** for the purpose of building the table.
- §3–§5 (handover documents, must-exist enforcement, per-section multi-signer sign-off) stay
  **Proposed** — S1 does not enforce them. Building the table now without enforcing §3–§5 risks
  none of §3–§5's content being wrong later; it only fixes the vocabulary and the grouping, which
  §3–§5 build on rather than revise.
- **One gap §2's table does not resolve, and S1 does not invent an answer for:** the Implementation
  stage's "Tech Lead: the change" signer has no backing gate in today's code — `feature_build_pr`
  is the *merge* decision (§2's Release readiness row), not a distinct review of the diff before
  merge. S1 records that slot with no signer wired (`signers: []`) rather than repurposing
  `feature_build_pr` early or fabricating a new gate; wiring it is S5's job ("Build chain as
  stages"), which also owns the PR-must-exist check.
- This closes the review S1 needs. It is not a review of §3–§5, which S2 must still open on its
  own before its spec is written (contract #22).

## Review 2026-09-26 — §3–§5 closed for spec S2

Reviewed against source (`REQUEST_STAGES`/`request_stages_view`/`request_section_signers`
`_helpers.py:1418-1540`, the ADR 0212 §3 refusal `_require_nonempty_gate_artifact`
`_helpers.py:5427`, the ADR 0212 §1 artifact table, the six-type packet registry
`packet_types.py:71-137`, and `_compute_and_store_required_personas` `dossier.py:288`) and
against the contract's C3/C4/C5. No open question blocks writing S2's spec and task files:

- **§3 (row not created until must-exist) is an extension of two precedents already built,
  not a new mechanism**: ADR 0185 §3's absence rule (a not-yet-live gate has no row) and
  ADR 0212 §3's refusal (`_require_nonempty_gate_artifact`, which today refuses *Approve* on
  four gate types whose artifact is empty). §3 generalizes the second into the first — instead
  of creating the row and refusing Approve, the row itself waits. **Accepted.**
- **§3's "must exist" is per-section, not a blanket per-stage lock — this resolves a real
  timing conflict, not a stylistic choice.** `ux_designer`'s `UX_INTENT_GATE` and
  `security_compliance`'s `SECURITY_REVIEW_GATE` are both attributed to the Design stage
  (ADR 0216 §2's table) but are produced by the **intake-layer** persona call
  (`dossier.py:288`), before Feature Planning has run — so they are ready and today already
  fire (sequence orders 1 and 4) while Design's `tech_lead` §11 section (spec + tasks) is
  still empty. A blanket "the Design gate opens only once spec + tasks exist" would move UX's
  and Security's sign-off *later* than today — a reorder S1's Review Notes and this ADR's own
  §2 table do not call for. **Each section's row is gated on that section's own must-exist
  artifact**; the stage's gate (all sections signed) still cannot pass until every section,
  including the late-arriving `tech_lead` one, is signed. This is the spec's own call to make
  explicit (recorded as a Verified Decision in S2, not silently assumed) — it does not change
  what already ships, only formalizes why it's correct to keep it.
- **§4 (concurrent, any-order, per-section signers; gate passes when all sign) is a real
  behavior change from S1, and this review says so rather than letting it pass as "just
  wiring."** Today `request_sequence` treats every persona in `_SIGNOFF_ORDER` as one
  sequential turn — Design's three signers (`ux_designer` order 1, `tech_lead` order 3,
  `security_compliance` order 4) each get the whole request "live" to themselves, one after
  another. §4 collapses them into one live *stage* whose sections can be worked in any order
  and whose signers act concurrently. This is exactly the change the contract asks S2 to make
  (C4) and is decision-complete to build; it is named here so S2's spec does not present it as
  a no-op consolidation the way S1 correctly did.
- **§5 (one handover document, typed sections, existing packets reused) needs one
  clarification to be buildable, and the natural answer is already implied by ADR 0212 §1 and
  statement #24**: a "handover" is **not** a new stored document and **not** a new packet
  type. ADR 0212 §1 already names, for every gate, the artifact a card shows and its
  producer — a `feature_spec` packet, `ux_intent`/`constraints` payload keys, build evidence,
  a PR. The stage's "handover" is the **existing per-gate artifacts of that stage's sections,
  read together** — a computed view over what already exists (the same pattern
  `request_stages_view`/`request_section_signers` already use for the stage table itself),
  not a seventh packet type and not a new table. The ADR 0099 cap stays frozen; this ADR's
  claim to lift it (§5) is **narrowed to "no new packet type is needed for S2"** — nothing in
  the contract's C3–C5 requires one. Two genuinely new presence checks are needed, neither a
  packet: **Design's "task file exists"** (a repo-side check, the same class of check
  `plan-context` already does against a request's tasks) and **Implementation's "an actual
  PR"** (the dossier's `pr_url`, already stored). Both are left to S2's own Verified
  Decisions, not to a further ADR revision — they are wiring, not shape.
- **What §3–§5 do not yet resolve, correctly left to S2:** whether a stage's per-section
  signatures still live as one `approvals` row per signer (today's shape, ADR 0212 §4 already
  requires each to record artifact kind/id/version/signer/time) with the *stage-passes*
  condition computed as "every required row for this stage is resolved-approved," or some new
  row shape. The minimal-footprint answer — keep one row per signer, add the AND — is
  recorded as S2's own call, not re-opened here.
- This closes the review S2 needs (contract #22). S3–S8 remain their own reviews.

## Review 2026-09-27 — §2's Implementation and Release readiness rows closed for spec S5

Reviewed against source (`section_artifact_ready`/`stage_gate_passed` `_helpers.py:1591-1678`,
`dossier_merge_gate_ledger` `_helpers.py:4043-4118`, `_maybe_open_closing_gate` `_helpers.py:4121-4186`,
`feature_build_pr`'s persona mapping `_helpers.py:2172`, the build-completion path
`agent_core/cli/plan_build.py:1010-1152`) and against the contract's S5 row ("Implementation (PR
must exist), Verification (after build), Release readiness"; acceptance: "No Implementation gate
without a PR URL; tests signed only after the build"). No open question blocks writing S5's spec:

- **Implementation's "an actual PR" must-exist is a one-line fix, not a new mechanism.**
  `section_artifact_ready("implementation", …)` today returns `True` unconditionally — the one
  must-exist column in ADR 0216 §2 that was never actually wired (S2's Start Here recorded this as
  out of scope, "S5's job"). `dossiers.pr_url` already exists and is set exactly once, when
  `feature_build_pr` opens (`plan_build.py:1149`). **Accepted**: the check becomes
  `bool(dossier.get("pr_url"))`, the same shape as every other must-exist read this dispatch
  function already does.
- **Verification's "after the build" is already true today and needs no code change.**
  `section_artifact_ready("verification", …)` already requires
  `_test_coverage_build_evidence(conn, org_id, dossier.get("pr_url"))` to be non-`None`, and that
  function reads evidence keyed off a build run against `pr_url` — a `test_coverage` gate cannot be
  ready before a PR exists. This was true before S2 wrote the check (S2 built the read; the
  dependency on `pr_url` was already there in what it read) and needs nothing new from S5 beyond
  confirming it, which this review does — **recorded as this spec's own Verified Decision so it is
  not silently assumed**, not re-derived as new work.
- **Release readiness's two signers already exist as working code — `dossier_merge_gate_ledger`
  (Tech Lead's per-repo merge decision, ADR 0179/phase-b/51) and the closing `feature_scope` gate
  opened by `_maybe_open_closing_gate` (Business Stakeholder's go/no-go, or the PM fallback, D5/D10)
  — neither has ever been read by `stage_gate_passed`.** `REQUEST_STAGES["release_readiness"]`
  carries `signers: []` today, so `stage_gate_passed("release_readiness", …)` returns `True`
  unconditionally regardless of whether any repo has actually decided. **Accepted**: give
  `stage_gate_passed` a bespoke branch for this one stage — the same shape `section_artifact_ready`
  already uses for Verification's two-artifact check, since neither signer fits the generic
  `(persona, kind, gate_type, section, conditional, order)` tuple (one is per-repo and multi-valued,
  the other has no `gate_type`/`section` of its own). No new approval type, no new table entry, no
  migration: read `dossier_merge_gate_ledger(...)["handoffs"]` (every row `merge_gate_state ==
  "decision_recorded"`, vacuously true with no live hand-offs) and the second (closing) `feature_scope`
  approval on the dossier's `run_id` (resolved — `status != "pending"`, mirroring `decision_recorded`'s
  own approved-or-rejected treatment, not "approved only": a killed feature still closes).
- **"Tech Lead: the change" — ADR 0216 §2's Implementation signer, and this ADR's first Review
  (S1) and S2's Start Here both named wiring it as "S5's job" — is reviewed here and found to need a
  real decision this spec does not have the authority to make silently, so it is deferred, not
  built.** The reference model this ADR's Context cites (`reference-sdlc-model.md` §7) does call for
  a Tech Lead "code review" gate distinct from the merge decision, so the signer's *existence* is a
  closed product-shape call (S1's review already accepted §2's table verbatim). What blocks *this*
  spec from wiring it is a real ordering conflict, not missing appetite: `feature_build_pr` is the
  **only** existing Tech Lead approval in this codebase (`_helpers.py:2172`), and it is created at
  build time but typically **resolved after Verification** (a Tech Lead merges once tests pass) —
  reusing it to satisfy Implementation's gate would make Implementation wait on an event that,
  today, routinely happens after Verification, which ADR 0216 §4 requires to stay strictly after
  Implementation. Satisfying it would instead require inventing a **second**, new Tech Lead approval
  type (a pre-Verification diff review, separate from the merge decision) with its own creation
  trigger, card and SPA surface — genuinely new product surface with no owner statement asking for
  a second sign-off point, and a real UX cost (Tech Lead now signs twice per feature) that only the
  owner should accept. **Not accepted for this spec.** The slot stays `signers: []`, unchanged from
  S1; `stage_gate_passed("implementation", …)` is `True` once the PR-exists check above passes,
  with no Tech Lead read. This corrects the first Review's framing ("wiring it is S5's job") to
  "deciding whether to build it at all is a still-open question past S5", and leaves it exactly
  that — recorded, not fabricated, not silently dropped.
- This closes the review S5 needs. S6–S8 remain their own reviews.

## Consequences

- One stage table replaces `SIGNOFF_STEPS`, `RATIFIED_PERSONA_APPROVAL_GATE`, `DOSSIER_GATE_TYPES`'s sequencing role, `_REQUEST_SECTIONS` and the SPA's `SECTIONS` / `featureStages`.
- §11 / §12 stop being status flips: they become sections of the Design / Analysis handover with a real signature.
- The build chain joins the sequence as the Implementation / Verification / Release stages; `test_coverage` moves after the build.
- In-flight requests keep the legacy shape (ADR 0185 §7's discriminator).

## Correction 2026-09-27 — the third Review's `pr_url` provenance claim is wrong (review of the built code, unit U35)

The third Review above states that "`dossiers.pr_url` already exists and is set exactly once, when
`feature_build_pr` opens (`plan_build.py:1149`)". That is **factually wrong**, and the review session
of the built U35 code (2026-09-27) verified the truth exhaustively against both DB backends: **the
build's PR is written only to the `feature_build_pr`/`ui_review` approval rows' `pr_url` column and
the run's `pr_number` (`plan_build.py:1149` is `db.create_approval(conn, run_id, "feature_build_pr",
result.pr_url)`). `dossiers.pr_url` is written exactly once, at `create_dossier` — the
PR-originated request's own PR (`POST /api/orgs/{id}/dossiers` body, optional per
`DossierOpenRequest`, D15 VD11) — and no code path ever updates it afterward.**

Consequences of building VD1 on the wrong provenance (`section_artifact_ready("implementation", …)`
→ `bool(dossier.get("pr_url"))`):

- A **PR-originated** request passes Implementation's must-exist from birth — before any build runs.
  Loose, not blocking.
- A **non-PR-originated** request (bug report, incident write-up, feature request — first-class per
  D15 VD11) with a ratified `ux_designer` and a UI-touching diff **deadlocks**: `cmd_build` opens
  `ui_review`, but its approve is now permanently refused (`_require_nonempty_gate_artifact`'s
  fallthrough → the `pr_url` read → always `False`, since nothing ever writes the build's PR to the
  dossier), `_approve_ui_review` — the one creator of the `feature_build_pr` merge gate — is
  unreachable, the merge decision is never recorded, and the closing gate never opens. The same
  provenance gap already silently limits phase-b/75's `test_coverage` approve for non-PR dossiers.

The U35 code implements VD1 as written; the defect is in this Review's factual premise, not in the
code-vs-spec match. **Owner ruling still open** — the options are: (a) write the build's PR back to
`dossiers.pr_url` (a new dossier write path — seam-adjacent, likely its own ADR), (b) re-key
Implementation's must-exist off the `feature_build_pr` approvals (`feature_build_pr_urls()`,
`_helpers.py:3766`) — a revision of VD1, (c) accept and document the limitation. Until ruled, the
gap is recorded in `map/05`'s `POST /api/approvals/{id}/approve` row and the phase-b implementation
log. The Review's other conclusions (the Tech Lead ordering conflict, the bespoke
`stage_gate_passed` branch, VD3's decision-recorded asymmetry) are unaffected — they were verified
against source and hold.

## Ruling 2026-09-27 — owner chose (a): write the build's PR back to the dossier

Owner's own words: "the pr is only needed after actual code implementation to verify its complete
but in initial request it's never required" — confirming (a) over (b)/(c): a non-PR-originated
request correctly has no PR at intake, and the gap is that nothing ever records the one the build
itself produces. Owner ruling: "send pr later in the process which also marks the gate in that
request as done" — the write-back is also what lets the gate resolve, not a separate step.

Implemented same session, `agent_core/cli/plan_build.py`'s `cmd_build`: the moment
`result.status == "proposed" and result.pr_url` (the same point that already creates the
`ui_review`/`feature_build_pr` approvals), and only when `--dossier-id` was given, a new
`agent_monitoring.db.update_dossier_pr_url(conn, run_id, dossier_id, pr_url)` writes the build's PR
onto `dossiers.pr_url`, overwriting whatever it held (empty for a non-PR-originated request, or the
request's own origin PR — the build's PR is the one `section_artifact_ready`'s checks need). No
change to `section_artifact_ready` or `_require_nonempty_gate_artifact` — the existing `pr_url`
reads now simply find something.

**A second, underlying bug surfaced while implementing this and is fixed in the same session**: the
tenant resolution this write depends on (`_run_tenant_id`, the same helper
`create_ui_review_approval`/`create_approval` already use) reads the `runs` table's own
`tenant_id`, which `cmd_build`'s `start_run_record` call stamped with a bare `"local"` — unlike its
siblings `cmd_plan` and `cmd_level2` in the same file, which both derive the real org from their
admitted packet's `tenant_id`. That meant every `ui_review`/`feature_build_pr` approval `cmd_build`
has ever created was tenant-stamped `"local"`, not the dossier's real org, for every org — not only
local dev use. Without this fix the new `pr_url` write-back would have inherited the same mismatch
and silently no-op'd (`UPDATE ... WHERE tenant_id = 'local'` matching nothing) for every real
customer request, i.e. exactly the case this correction exists to fix. `cmd_build` now stamps
`admitted_spec.packet.get("tenant_id") or "local"`, mirroring `cmd_level2`'s pattern exactly. This
was not previously named in any ADR or spec; recorded here because it was found in the course of
closing this one, not as a separate ruling.

## Correction 2026-09-30 — a native build report and a person can also set the PR link

The 2026-09-27 ruling wrote the build's PR back only from the hosted `cmd_build`. A build reported
from a local Claude Code session (`report-run` → `POST /api/runs`) never set it, so the request
stayed short of "built" with an empty link. Two additions, same store function
(`update_dossier_pr_url`, now taking an optional `tenant_id` so a hand-set link, which has no run,
can name the org — the `create_approval(tenant_id=)` pattern):

1. **Automatic.** A `succeeded` `build`/`feature-build` report with a PR number and a dossier
   (direct or via a dossier-subject packet) sets `dossiers.pr_url` server-side, best-effort. The URL
   is derived, not reported: the packet's first repo connection (else the report's `repo` matching
   exactly one org connection) → its `remote_url` + the PR number. GitHub connections only. The
   response gains `pr_link` (`"set"`, or a plain reason); a failure never fails the ingest. The
   plugin and `RunIngestRequest` are unchanged.
2. **By hand.** `PUT /api/dossiers/{id}/pr-url` — assigned Tech Lead or org admin
   (`_require_assigned_or_substitute`, as `feature-score`), a GitHub PR link only, canonicalised to
   `https://github.com/owner/repo/pull/N`. Not a decision act, so a PAT may call it.

**Precedence:** last write wins in both directions — the build's actual PR overwrites (as ruled
above) and a hand correction overwrites. Not covered: non-GitHub hosts (`parse_pr_url` is
GitHub-only) fall back to the hand-set link.

## Correction 2026-09-30 (b) — a native build is found, moves the request on, and §10's status is read live

Setting the link was not enough: after a Claude Code build report, Verification still read
"Waiting for a PR / a Feature Build run" and no sign-off could happen. Three causes, one fix each
(owner rulings 2026-09-30):

1. **One definition of "a build run".** The build-evidence lookup (`_test_coverage_build_evidence`
   — the Verification must-exist check, the evidence a `test_coverage` gate carries, U28's version)
   and `cmd_open_dossier`'s §10 check matched `action == "build"` only, so a native `feature-build`
   run was never found. Both now use `FEATURE_BUILD_ACTIONS`. Unchanged: `succeeded` only, same
   org, same `pr_number` as the request's link.
2. **Setting the link moves the request on.** The hosted `cmd_build` calls
   `_open_next_sequence_step` once its PR exists; the report ingest and `PUT /api/dossiers/{id}/pr-url`
   did not, so Implementation passed but Verification's gate was never opened. Both now make the
   same idempotent call after a successful link write (best-effort on the ingest).
3. **§10's shown status is derived, not stored.** `sections["10"]` is written once, at open, as
   `waiting_for_pr`/`waiting_for_build`. The request read now derives it from the same lookup as
   the gate: build evidence found → `pending_review`; a link but no evidence → `waiting_for_build`.
   Nothing is written back, and flow decisions still read the stored value (both are "not
   resolved"). The §10 artifact also carries the live `build_evidence`, so a gate opened before its
   build (legacy requests) shows it; the auto-persona verdict still reads only the gate's own
   evidence and still fails closed without it (ADR 0053 §4).

## Correction 2026-09-30 (c) — the full report, this request's builds only, live first

Owner rulings 2026-09-30, alongside [ADR 0229](0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md)
(which replaces the single `pr_url` with a list of links):

1. **The whole report reaches the card** ("character limit needs to be removed from web app get
   all text"). A native report's text was counted (`runs.report_chars`) and thrown away. The
   ingest now keeps it in the run's `context_snapshots` row as `feature_build.self_check_report`
   (merged into any snapshot the report carries) — no migration, no plugin or `RunIngestRequest`
   change. Nothing between `report-run` and the card truncates it; the card may collapse it
   behind "Show all".
2. **Evidence belongs to this request** ("it should match against the right request"). One lookup,
   `_helpers.request_build_evidence`, used by every reader. A run counts when it is `succeeded`, a
   build action, in the same org, **and** its `dossier_id` is this request or its `packet_id` is
   one of this request's packets, **and** its repo + PR number match one of the request's links.
   A hosted `build` run naming neither (today's `cmd_build` records none) keeps the old org +
   PR-number match.
3. **The card shows the live evidence first**; the gate's copy saved at open is the fallback only.

## Correction 2026-09-30 (d) — Release readiness holds no merge decision

[ADR 0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)
supersedes this ADR's §2 Release readiness row. The row now reads: gate question *Is it ready to
close?*; inputs — the app's goal review of every PR link against the request and its acceptance
criteria, the verification summary, the value estimate; must-exist — that review has run (or
failed with a visible marker) for every PR link, **advisory, never holding the gate**; signer —
the Business Stakeholder's go/no-go (the PM fallback, admin substitute) only. The merge ledger,
"every live repo's merge decision recorded" and "Tech Lead: merge" are removed: the app holds no
merge decision and merging happens in GitHub. `stage_gate_passed("release_readiness")` reads only
the closing `feature_scope`.
