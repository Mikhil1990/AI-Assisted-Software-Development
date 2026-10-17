# 0151. Every step has one owning persona; only that persona or the org admin acts on it, and a coding tool's token never decides

**Status:** Accepted (code built — unit R19, spec [phase-d/30](../constitution/specs/phase-d/30-r19-server-reads-claude-code-submits/spec-plan.md)) **Changed 2026-10-18 (owner review):** The merge-gate row no longer applies: [ADR 0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) removed the merge decision from the app.
**Date:** 2026-09-17
**Supersedes:**
- [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §5's eligible-signer **set** (`architect | product_manager | tech_lead`). The level-1 gate is the Product Manager's. §5's "the requester may not resolve their own request" and "the admin's role at intake is bookkeeping" **stand**.
- [ADR 0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) decision 4's "open to any org member" for the `pr_review` gate. It becomes the Tech Lead's. Everything else in 0064 (posts on a human decision, never blocks merge) **stands**.
- The PM-owned `feature_spec` **dossier gate** on §03 ([ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md), carried into [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)'s `RATIFIED_PERSONA_APPROVAL_GATE`). §03 is ratified by the PM's level-1 decision. The rest of 0100 (the computed, ratified persona set) **stands**.
- The Product Manager as approver of the generated plan (`feature_spec_build`, phase-2/04). The plan is the Tech Lead's.

**Upholds:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §4–§6 (drafting is persona-gated; Claude Code only submits; one step, one persona, first action wins), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 (the admin is the substitute), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7 (two mandatory stops — this removes stops, adds none), [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) (a build needs a signed plan; the signature moves, the rule does not).

**Raised by:** the R19 Mode A session (2026-09-17). The product owner stated the rule — *"let each persona do its role, and only the admin has authority to override"* — and a sweep of every approval type in `agent_monitoring/api/_helpers.py` found where the code breaks it.

## Context

A persona check exists for the dossier gates (`_require_assigned_or_substitute`), `ui_review`, `cloud_change`, `seam_change`, `drift_check`, and the `sre_ops` branches of section ratification and `pr_review`. Everywhere else, **any org member can resolve the gate**:

- `feature_spec_build` (plan approval), `feature_build_pr` (merge), `planning_question`, `section_ratification` for every persona but `sre_ops`, `profile_ratification`, `code_correction_patch`, `policy_guardrail`, the normal `pr_review`, and the `hold` verb on **any** gate.
- `POST /api/packets/{id}/sign` and `POST /api/packets/absent` check nothing beyond org membership.

And three places give one step to more than one persona, or the same persona twice:

- Level-1 is resolvable by any one of Architect, PM or Tech Lead (ADR 0104 §5).
- The PM approves a feature up to three times: level-1, the `feature_spec` §03 gate, then `feature_spec_build`, although the PM "approves features, not the tech plan".
- **A personal access token passes every decision route.** CSRF is the only difference between a cookie and a bearer caller (`_check_csrf`), so a Claude Code session holding a PAT can sign, approve, ratify and reject today, contradicting ADR 0149 §4.

## Decision

### 1. Every gate, sign and ratify action has exactly one owning persona

| Step | Owner |
|---|---|
| Level-1 decision (approve the feature, ratify the persona set; ratifies dossier §03) | **Product Manager** |
| Opening and closing `feature_scope` (worth building / go-no-go, §01) | Business Stakeholder when ratified; otherwise the **Product Manager** (was: Architect) |
| `test_coverage` / `ux_intent` / `security_review` | QA / Test Owner · UX Designer · Security / Compliance (unchanged) |
| Drafting a plan or level-2 plan, marking it ready to build (`feature_spec_build`), building | **Tech Lead** |
| Merge gate (`feature_build_pr`, `code_correction_pr`) and PR impact review (`pr_review`) | **Tech Lead** |
| `code_correction_patch`, `policy_guardrail` | **Tech Lead** |
| `planning_question` | the persona the question is addressed to (ADR 0108 §1's tag; its §2 fallback chain decides the assignee, not who may answer) |
| `section_ratification` | the section's accountable persona (`SECTION_ACCOUNTABLE_PERSONA`) |
| `profile_ratification` (product facts) | **Product Manager** |
| Sign / mark absent on a packet | the persona that produces that packet type (`producer_persona_or_agent`); `feature_spec` (produced by an agent) → **Tech Lead** |
| `cloud_change`, `sre_ops` ratification and escalation | SRE / Ops (unchanged) |
| `hold` on any gate | whoever may resolve that gate |

**No step is owned by two personas, and no persona approves the same feature twice.** The PM's `feature_spec` gate is removed; the PM's level-1 approval flips §03 to `ratified`.

### 2. Only the owning persona or the org admin may act; everyone else gets a 403

The check is the existing shape — assigned to the slot, **or** org admin as substitute (ADR 0045 §5). Unchanged from ADR 0104 §5: the requester may not resolve their own level-1 decision, not even as admin. First action wins between the admin and the assignee (ADR 0149 §5).

**A gate with no dossier** (`pr_review`, `code_correction_*`, `policy_guardrail`, product `section_ratification`, `profile_ratification`, a plan drafted without a dossier) resolves its persona through the **org-scoped slot** (`org_personas`, the ADR 0063 table), then the admin. The org-scoped slot, until now `sre_ops` only, therefore also accepts `tech_lead`, `product_manager` and `architect`. A dossier's own assignment wins over the org slot when a dossier exists.

A recommendation (ADR 0037/0062) stays open to anyone: it is advice, never a decision.

### 3. Drafting is checked the same way, on the server, before any model call

The persona allowed to draft a workflow step is its owner under §1. The check is authoritative on the server, at every place a draft can start or land:

- the plan-submission route Claude Code uses (ADR 0152),
- `POST /api/jobs` for a drafting action started by a person (`plan`, `level-2`),
- the CLI's pre-flight in `agent-cli plan` / `level-2`, which asks the server and **fails closed** before spending model tokens (the ADR 0101 §2 shape — no override flag).

Automatic triggers (a level-1 approval queueing level-2, a ticket webhook, a planning-question replay, a recycle) are not a person drafting. They run on our servers (ADR 0149 §1) and their output lands **for** the owning slot, which is who marks it ready.

A proposal — a bug report, a feature idea, a work request — stays open to anyone (ADR 0149 §6). The check starts where the workflow starts.

### 4. A token never decides

Every route that approves, rejects, holds, recycles, kills, signs, marks absent or ratifies **refuses a bearer (PAT) caller with 403**. Those actions need a signed-in browser session. This is what makes ADR 0149 §4 true in code rather than in prose. Nothing in `agent_core/`, `claude_plugin/` or `vscode_extension/` calls these routes today, so no working path breaks.

## Consequences

- **Fewer stops, not more.** The PM loses two per feature; the Architect loses level-1. ADR 0094 §7's two mandatory stops are untouched.
- **Admins must assign org-level slots** for Tech Lead (and PM/Architect where no dossier exists); until they do, those gates fall to the earliest admin as substitute, flagged — the ADR 0063 behaviour.
- **A PM who raises a request cannot approve it at level-1**; the admin (if not the requester) substitutes. Accepted — it is 0104 §5's existing rule, now hitting one persona instead of three.
- **Auto coverage (ADR 0053) for `product_manager`** loses its `feature_spec` gate; it is removed from `COVERED_AUTO_PERSONAS`. Level-1 is never auto-decided (ADR 0104).
- The Business Stakeholder's `feature_scope` gate is a different role (is it worth building) from the PM's (is this the feature) and is left as is.

## Rejected

- **Keep any one of three signers at level-1 for throughput.** Rejected by the owner: two people able to act on one step is the overlap gates exist to prevent; the admin already covers absence.
- **Keep the PM's §03 gate as "confirm the written spec".** Rejected: the PM approves features once.
- **Let the PM keep approving the technical plan.** Rejected: the PM approves features, not tech plans.
- **Enforce "never approve from Claude Code" in the plugin only.** Rejected: a PAT and `curl` bypass it; the boundary belongs on the server (ADR 0101 §3's reasoning).
- **Add a Developer persona slot to build.** Not chosen: the Tech Lead implements; a person who builds is assigned the Tech Lead slot.
