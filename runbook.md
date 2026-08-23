# Runbook — what to paste into each new session

Copy one row's prompt into a fresh session. Work top to bottom. That's the whole file.

`CLAUDE.md` carries the process; this carries the order. Written 2026-08-23.

### Thinking effort (set on the session before you paste)

Each paste below is its own session. Pick effort from the prompt kind, not from habit.

| Session you are pasting | Effort | Why |
|---|---|---|
| Any **Mode A** prompt (`decision session` … `No code`) | **high** | Open decisions; guessing here encodes into `tasks/` |
| **phase-d/01** Mode B (all four sessions: Alembic, tables/scoping, auth/OIDC, sign-in UI) | **high** | Auth, default-deny, dual-store scoping |
| Later Mode B (`task 01`, `task 02`, …) once that spec's Mode A is done and the task file has evaluation criteria | **medium** | The task file is the worklist; still run pytest and close the docs loop |

Do not drop verification because effort is medium. If a Mode B session hits a seam, an open decision, or a closed decision offered as a fork, stop and treat it as high (or go back to Mode A).

---

## Phase D — Product Surfaces (do this first; it's sequenced ahead of Phases 2–4)

### Spec 01 — Accounts, Orgs & Repo Connections — buildable now, 4 sessions

```
Refer to CLAUDE.md and runbook.md. Run phase-d/01, task 01 — FIRST SESSION ONLY: steps 1-3 (Alembic adoption). Stop before step 4.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/01, task 01 — SECOND SESSION: steps 4-6 (identity tables, tenant backfill, required-positional org_id scoping).
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/01, task 02 (auth mode, OIDC, tokens, scoped routes).
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/01, task 03 (sign-in, org, repo & token screens).
```

### Specs 02–09 — decision session first, then one session per task file

For each spec below, paste the **A** prompt. When it finishes it tells you how many task files it
wrote — then paste the **B** prompt once per task file, `task 01`, `task 02`, …

**02 — Agent Registry & Capability Card**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/02 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/02, task 01.
```

**03 — Actor Chain & Attribution**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/03 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/03, task 01.
```

**04 — Workspace Shell & Navigation**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/04 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/04, task 01.
```

**06 — Onboarding & First-Run**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/06 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/06, task 01.
```

**07 — VS Code Surface Parity**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/07 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/07, task 01.
```

**08 — Notification & Async Approval**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/08 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/08, task 01.
```

**09 — Session & Org Context Memory**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/09 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/09, task 01.
```

**05 — Command Center (Fleet View) — run this LAST in Phase D**
```
Refer to CLAUDE.md and runbook.md. Run phase-d/05 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/05, task 01.
```
A fleet view over a queue nobody submits to is empty. Run it after something enqueues — either
phase-2/03 or phase-4/03 below, whichever you reach first.

---

## Phase 2 — Specs & Code Generation

Both specs already have `tasks/` files, **but their decisions are still open** — so each still needs
a Mode A session first, which may rewrite those task files.

**phase-2/03 — Ticketing Intake** *(6 open decisions; #1 "which provider first — Jira / ADO / Linear" blocks the rest)*
```
Refer to CLAUDE.md and runbook.md. Run phase-2/03 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-2/03, task 01.
```

**phase-2/04 — Spec Approval UI** *(needs phase-d/01's auth done first)*
```
Refer to CLAUDE.md and runbook.md. Run phase-2/04 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-2/04, task 01.
```

---

## Phase 3 — Production Diagnostics

**phase-3/05 — RCA → Policy Guardrail Flow** *(the loop's missing feedback edge — highest value here)*
```
Refer to CLAUDE.md and runbook.md. Run phase-3/05 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-3/05, task 01.
```

**phase-3/04 — Prod UX Error Digest** *(needs an observability source and a scheduler)*
```
Refer to CLAUDE.md and runbook.md. Run phase-3/04 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-3/04, task 01.
```

**phase-3/03 — Live Incident Ingestion** — deferred on purpose until a customer needs it. Skip unless
that changes.

---

## Phase 4 — Operational & Compliance Audits

**phase-4/03 — Scheduled Audit Runner** *(run first in this phase — 01 and 02 both need the scheduler)*
```
Refer to CLAUDE.md and runbook.md. Run phase-4/03 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-4/03, task 01.
```

**phase-4/01 — Compliance & Architecture Audit**
```
Refer to CLAUDE.md and runbook.md. Run phase-4/01 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-4/01, task 01.
```

**phase-4/02 — Infra & Messaging Digest** *(furthest from the wedge — last)*
```
Refer to CLAUDE.md and runbook.md. Run phase-4/02 — Mode A decision session. Close its open decisions with me, then write the task files. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-4/02, task 01.
```

---

## Things you don't need to type — they're already in CLAUDE.md

One spec per session · never commit or push unasked · never add tests unasked · seam change means
stop and write an ADR · a closed decision is not a choice · every session appends to
`docs/status/<phase>-implementation-log.md` and closes its docs loop before ending.

Test baseline as of 2026-08-23: `uv run pytest` → **81 passed**.

## Stop the session if

It writes code in a Mode A session · it offers a settled decision as a fork · it reports a checkpoint
done without showing the command output · it ends with code written but no log entry · it wanders
into a second spec.
