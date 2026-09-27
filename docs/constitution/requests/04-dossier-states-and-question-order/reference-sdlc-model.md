# Reference — the owner's ChatGPT summary (statement #4)

Pasted by the owner on 2026-09-26 as input to this request. Kept verbatim so later sessions read the
same text. **It is input, not a decision.** What this request adopts from it is recorded in ADRs and
the contract, not here.

---

# SDLC Stage, Gate and Handover Model

## 1. Core Principle

The system must **not construct a workflow around personas**.

The workflow is anchored on:

**Work Type → SDLC Stages → Gates → Required Handover → Next Stage**

Personas are assigned to the relevant gates based on responsibility, approval, review, or evidence requirements.

The system should support different work types:

* Feature
* Enhancement
* Bug
* Incident
* Security
* Tech Debt
* Hotfix
* Compliance

All work types use the same **core SDLC lifecycle**, but individual types can:

* Skip stages
* Combine stages
* Require additional gates
* Require additional evidence
* Use expedited paths
* Trigger mandatory post-release activities

---

# 2. Canonical SDLC Lifecycle

The default lifecycle is:

**1. Intake → 2. Triage → 3. Analysis → 4. Design → 5. Implementation → 6. Verification → 7. Release Readiness → 8. Deployment → 9. Monitoring / Closure**

Each stage has:

1. Purpose
2. Activities
3. Required inputs
4. Expected outputs
5. Gate criteria
6. Handover package
7. Responsible participants

A work item should not progress simply because a person completed an activity.

It progresses when the **required stage output exists and the gate conditions are satisfied**.

---

# 3. Stage 1 — Intake

## Purpose

Capture the request and establish the initial work item.

## Typical inputs

* User request
* Problem description
* Selected work type
* Attachments/evidence
* Reported impact
* Requesting team/person
* Existing system/product context

## Activities

* Create work item
* Identify initial scope
* Identify affected product/system
* Capture urgency and business context
* Record requester

## Output

**Intake Record**

Minimum information:

* Work type
* Problem/request
* Product/system
* Requester
* Initial business context
* Initial urgency
* Initial impact

## Gate

**Intake Gate**

Question:

> Is this request sufficiently captured to be triaged?

Possible outcomes:

* Accept for triage
* Request more information
* Reject/close
* Duplicate/link to existing work

## Handover

**`intake_handoff`**

Contains enough structured information for triage.

---

# 4. Stage 2 — Triage

## Purpose

Determine what the request actually represents and what level of response it needs.

## Activities

* Validate work type
* Determine priority
* Determine severity/impact
* Identify affected systems
* Determine urgency
* Detect duplicates
* Identify dependencies
* Identify whether emergency handling is required
* Identify additional review requirements

## Important distinction

The selected label from the requester is an **initial classification**, not necessarily the final classification.

AI/system may recommend a classification, but the workflow should preserve:

* Requested type
* AI-recommended type
* Final approved type

## Output

**Triage Decision**

Example:

```text
Type: Bug
Priority: High
Severity: Major
Affected system: Payments
Expedited path: No
Security review required: Yes
Architecture review required: No
```

## Gate

**Triage Gate**

Question:

> Do we understand what type of work this is and what process it should follow?

## Handover

**`triage_handoff`**

Includes:

* Final work classification
* Priority
* Severity
* Scope boundary
* Initial ownership
* Required reviewers
* Required gates
* Required evidence
* Workflow path

---

# 5. Stage 3 — Analysis

## Purpose

Understand the problem before deciding how to solve it.

## Activities

* Clarify requirements
* Understand business intent
* Identify acceptance criteria
* Analyze current behavior
* Identify root cause for bugs/incidents
* Identify business rules
* Identify edge cases
* Perform impact analysis
* Identify dependencies
* Identify affected users/systems
* Identify risks
* Identify data/security/compliance implications

## Output

**Problem / Requirements Definition**

Depending on work type this may contain:

* Problem statement
* Goal
* Scope
* Out of scope
* Requirements
* Acceptance criteria
* Business rules
* Edge cases
* Impact analysis
* Dependencies
* Risks
* Root cause
* Incident findings

## Gate

**Analysis Gate**

Question:

> Do we understand what needs to change and why?

## Handover

**`analysis_handoff`**

This should be sufficiently complete for design/planning.

---

# 6. Stage 4 — Design

## Purpose

Define how the approved requirement/problem will be solved.

## Activities

* Technical design
* Architecture assessment
* API/data/interface design
* UX design where applicable
* Security design
* Operational considerations
* Migration strategy
* Rollback strategy
* Test strategy
* Dependency planning
* Impact assessment

## Output

Depending on complexity:

* Technical design
* Architecture decisions
* UX intent
* Data/API changes
* Deployment considerations
* Test approach
* Rollback approach

For larger changes, the architecture documentation may use the organization's arc42 structure.

## Gate

**Design Gate**

Question:

> Is there an acceptable implementation approach with identified risks and dependencies?

## Handover

**`design_handoff`**

Should contain the approved implementation approach.

For architecture-heavy work this can include:

**`repo_handoff`**

with the relevant architecture decisions and implementation context for the repository.

---

# 7. Stage 5 — Implementation

## Purpose

Build/configure the approved change.

## Activities

* Coding
* Configuration
* Database changes
* Infrastructure changes
* Documentation updates
* Automated tests
* Code review
* Build/package creation

## Output

**Implementation Complete**

Typical evidence:

* PR
* Commit(s)
* Build
* Unit tests
* Configuration changes
* Migration scripts
* Documentation updates

## Gate

**Implementation Gate**

Question:

> Is the implementation complete enough to enter formal verification?

Typical conditions:

* Code completed
* Code review completed
* Build successful
* Required developer tests passed
* Required implementation evidence attached

## Handover

**`verification_handoff`**

Contains:

* Code/build reference
* Changed components
* Test execution results
* Known limitations
* Migration requirements
* Environment requirements

---

# 8. Stage 6 — Verification

## Purpose

Determine whether the implemented change satisfies the intended requirement and does not introduce unacceptable regressions.

## Activities

* Functional testing
* Integration testing
* Regression testing
* Performance testing where required
* Security testing where required
* Acceptance testing
* Test evidence collection

## Output

**Verification Result**

Contains:

* Test plan
* Test execution
* Results
* Failed tests
* Defects
* Regression results
* Acceptance result

## Gate

**Verification Gate**

Question:

> Does the implementation satisfy its acceptance criteria and required quality checks?

Possible outcomes:

* Passed
* Failed → return to Implementation
* Partially accepted with approved exceptions

## Handover

**`release_candidate`**

Contains the evidence required to determine release readiness.

---

# 9. Stage 7 — Release Readiness / Approval

## Purpose

Determine whether the verified change is safe and authorized to release.

This is where additional organizational controls are applied.

## Possible checks

* Product/business approval
* Security approval
* Compliance approval
* Architecture approval
* Operational readiness
* Deployment readiness
* Release notes
* Migration readiness
* Rollback readiness
* Monitoring readiness

Not every work type requires every check.

## Gate

**Release Readiness Gate**

Question:

> Has the required evidence and approval been obtained to release this change?

## Handover

**`release_handoff`**

Contains:

* Approved release candidate
* Verification evidence
* Required approvals
* Deployment instructions
* Rollback instructions
* Monitoring requirements
* Release notes

---

# 10. Stage 8 — Deployment / Release

## Purpose

Move the approved change into the target environment.

## Activities

* Deployment
* Migration
* Configuration changes
* Feature flag activation
* Canary/controlled rollout
* Rollback if required

## Output

**Deployment Result**

Contains:

* Version released
* Environment
* Deployment timestamp
* Deployment result
* Migration result
* Rollout status
* Rollback status if applicable

## Gate

**Deployment Verification Gate**

Question:

> Was the change deployed successfully and is the system behaving as expected?

## Handover

**`production_handoff`**

Contains production state and monitoring/validation information.

---

# 11. Stage 9 — Monitoring / Closure

## Purpose

Confirm the change achieved the intended result and formally close the work.

## Activities

* Production monitoring
* Validate expected behavior
* Check operational metrics
* Confirm incident-free period where required
* Confirm business acceptance
* Document lessons learned
* Update documentation
* Close work item

For incidents:

* Postmortem
* Root cause documentation
* Corrective actions
* Preventive actions

For compliance:

* Evidence archival
* Audit trail completion

## Gate

**Closure Gate**

Question:

> Has the outcome been verified and is all required evidence/documentation complete?

## Final Handover

**`closure_record`**

Contains:

* Final outcome
* Production validation
* Acceptance
* Evidence
* Lessons learned
* Follow-up actions
* Links to related work

---

# 12. Gates vs Handover

These are separate concepts.

### Gate

A **decision/checkpoint**.

Example:

> Can this work move from Analysis to Design?

### Handover

The **information/evidence package** required by the next stage.

Example:

```text
Analysis
    ↓
analysis_handoff
    ↓
Analysis Gate
    ↓
Design
```

The gate should validate the handover rather than merely validate that someone performed a task.

---

# 13. Common Transition Model

Every transition should conceptually follow:

```text
Current Stage
      ↓
Generate Required Outputs
      ↓
Create Handover
      ↓
Run Gate Checks
      ↓
Approval / Decision
      ↓
Next Stage
```

A transition should therefore be represented as something similar to:

```text
from_stage
to_stage
handover_requirements
gate_requirements
required_approvals
evidence_requirements
conditions
```

---

# 14. Work Types Are Workflow Variants

The eight work types should **not become eight separate workflows**.

They are variants of the common lifecycle.

## Feature

Usually:

**Intake → Triage → Analysis → Design → Implementation → Verification → Release → Deployment → Closure**

Requires stronger requirements, acceptance criteria and often UX/product/design involvement.

## Enhancement

Similar to Feature, but usually anchored on an existing capability and existing architecture.

## Bug

Typically:

**Intake → Triage → Analysis → Implementation → Verification → Release → Closure**

Analysis should emphasize:

* Reproduction
* Root cause
* Impact
* Regression prevention

## Incident

Special operational path:

**Intake → Triage → Mitigation/Recovery → Verification → Closure**

Then potentially:

**Postmortem → Corrective Work**

The immediate goal is restoring service, not necessarily completing the permanent fix.

## Hotfix

Expedited path:

**Triage → Analysis → Implementation → Focused Verification → Emergency Release Approval → Deployment → Monitoring**

The normal controls are compressed, not necessarily removed.

## Security

Uses the normal lifecycle but adds mandatory security controls.

Example:

**Analysis → Security Review → Design/Implementation → Security Verification → Release Approval**

## Compliance

Uses the normal lifecycle with mandatory:

* Traceability
* Evidence
* Required approvals
* Audit documentation

## Tech Debt

Usually follows the normal lifecycle with lighter business/product requirements, but potentially deeper technical analysis/design.

---

# 15. Personas Are Participants, Not Stages

The existing persona model should therefore be retained but moved underneath the lifecycle.

Example:

| Persona               | Primary Responsibility                               |
| --------------------- | ---------------------------------------------------- |
| Business Stakeholder  | Business scope/priority and business go/no-go        |
| Product Manager       | Product intent, requirements, intake/product gate    |
| Domain Expert         | Business rules and domain correctness                |
| Tech Lead             | Technical impact and implementation/change decisions |
| QA / Test Owner       | Test strategy and verification adequacy              |
| Architect             | Architecture decisions and repository handoff        |
| UX Designer           | UX intent and UI review where applicable             |
| SRE / Ops             | Operability, deployment and cloud-change controls    |
| Security / Compliance | Security/compliance constraints and mandatory review |

These participants are dynamically attached to the applicable **stage/gate**, rather than defining the sequence.

---

# 16. AI-Generated Workflow

When a user submits a request, AI should not ask:

> "Which persona should handle this?"

Instead AI should determine:

```text
1. Work Type
2. Impact / Risk
3. Required SDLC stages
4. Required gates
5. Required handovers
6. Required evidence
7. Required participants
8. Possible expedited/exception path
```

The generated sequence should therefore look like:

```text
Request
  ↓
Triage
  ↓
Analysis
  ├── Product clarification
  ├── Domain clarification
  └── Impact analysis
  ↓
Analysis Handover
  ↓
Analysis Gate
  ↓
Design
  ├── Architecture review
  ├── UX review
  └── Security review (if required)
  ↓
Design Handover
  ↓
Design Gate
  ↓
Implementation
  ↓
Verification
  ↓
Verification Gate
  ↓
Release Readiness
  ↓
Deployment
  ↓
Monitoring
  ↓
Closure
```

AI should decide **which branches are applicable**, but the canonical stages and transition model remain stable.

---

# 17. Recommended Workflow Data Model

The system should conceptually model:

```text
WorkItem
 ├── work_type
 ├── priority
 ├── severity
 ├── risk
 ├── current_stage
 ├── workflow_definition
 │
 ├── Stage
 │    ├── status
 │    ├── outputs
 │    ├── handover
 │    └── participants
 │
 ├── Gate
 │    ├── checks
 │    ├── approvals
 │    ├── evidence
 │    └── decision
 │
 └── AuditTrail
```

The key principle is:

**Persona = who participates**

**Stage = where the work is**

**Gate = whether it may proceed**

**Handover = what must be transferred**

**Work Type = what kind of work it is**

**Evidence = why the gate decision is valid**

---

# 18. Core Design Principle for the Product

The product should ultimately generate **a dynamic workflow from a stable SDLC ontology**.

The ontology defines the canonical concepts:

```text
Work Types
     ↓
Stages
     ↓
Transitions
     ↓
Gates
     ↓
Handover Contracts
     ↓
Evidence / Approvals
     ↓
Participants
```

AI is responsible for **instantiating and tailoring** this model for each request.

AI should not invent an entirely new process around the people involved.

The workflow should remain recognizable across organizations, while the required gates, evidence, approvals and participants can be configured according to risk, work type, product and organizational policy.
