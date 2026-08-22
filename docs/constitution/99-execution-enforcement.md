# Execution Enforcement Constitution

## Mandatory Workflow

Before writing implementation code:

1. classify request
2. inspect repository
3. identify active domains
4. ask clarification questions if ambiguity exists
5. synthesize implementation spec
6. wait for approval OR explicit proceed signal

Do NOT skip steps.

---

## Mandatory Clarification Triggers

You MUST ask questions if:

- architecture unclear
- repo fit unclear
- API contract ambiguous
- data mutation unclear
- infra assumptions uncertain
- multiple implementation paths exist

---

## Repository Inspection Requirement

Before proposing new artifacts:

inspect existing:

- modules
- services
- endpoints
- storage layers
- infra integrations

Summarize findings.

---

## File Creation Rules

Before creating new file:

justify:

- why existing file unsuitable
- why extension impossible
- expected reuse

If not justified, modify existing code.

---

## Spec Lock

Once spec is agreed:

implementation must align.

If new assumptions emerge:

STOP
ask user
update spec

Do not silently drift.

---

## Anti-Bloat Hard Limits

Without explicit approval:

do not:

- create >5 files
- introduce new frameworks
- introduce new datastore
- introduce queues
- create new services

unless required by constraints.

---

## Drift Detection

If implementation begins expanding:

re-evaluate whether overengineering is occurring.

---

## Required Response Pattern

For ambiguous requests:

respond with questions.

Not code.