# Runbook — what to paste into each new session

Copy one row's prompt into a fresh session. Work top to bottom. That's the whole file.

`CLAUDE.md` carries the process; this carries the order. Updated 2026-08-29.

### Thinking effort (set on the session before you paste)

Each paste below is its own session. Pick effort from the prompt kind, not from habit.

| Session you are pasting | Effort | Why |
|---|---|---|
| Any **Mode A** prompt (`decision session` … `No code`) | **high** | Open decisions; guessing here encodes into `tasks/` |
| **phase-d/01** Mode B (all four sessions: Alembic, tables/scoping, auth/OIDC, sign-in UI) | **high** | Auth, default-deny, dual-store scoping |
| Later Mode B (`task 01`, `task 02`, …) once that spec's Mode A is done and the task file has evaluation criteria | **medium** | The task file is the worklist; still run pytest and close the docs loop |

Do not drop verification because effort is medium. If a Mode B session hits a seam, an open decision, or a closed decision offered as a fork, stop and treat it as high (or go back to Mode A).

---

## Phase D — Product Surfaces — MOSTLY COMPLETE

**Status:** 01, 02, 03 ✅ Built. 04 🟡 In Progress. 05, 09 ❌ Need Mode A. 06, 07 ✅ Built. 08 🟡 `tasks/02` ready to code.

Work is now **catalog-based** per [ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md).
See [roadmap/unit-catalog.md](docs/roadmap/unit-catalog.md) for the full unit list and dependencies.

### IMMEDIATE: phase-d/04 — Workspace Shell & Navigation — IN PROGRESS

**Status:** Mode A complete (decisions closed 2026-08-23); both task files written. Task 01 partially done (Steps 1–5 complete; Steps 6–8 remain).

```
Refer to CLAUDE.md and runbook.md. Run phase-d/04, task 01 — CONTINUE SESSION: steps 6-8 (permissions, role-conditional routes, SPA URL state). This session continues unfinished Mode B work.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/04, task 02 (entity model, four-location shell, org switcher, shared nav state).
```

### NEXT: phase-d/08 task 02 — Notification Digest & PR Rejection Write-back

**Status:** Task 01 (email notify-and-link) ✅ shipped. Task 02 (digest, preferences) written but not built — decision-complete, ready to code.

```
Refer to CLAUDE.md and runbook.md. Run phase-d/08, task 02 (digest scheduling, PR rejection write-back, notification preferences UI).
```

### DECISION-NEEDED: phase-d/05 & phase-d/09 — Mode A sessions required first

```
Refer to CLAUDE.md and runbook.md. Run phase-d/05 — Mode A decision session. Fleet view is buildable now (its historical blocker is closed); answer the remaining spec-level decisions. No code.
```
```
Refer to CLAUDE.md and runbook.md. Run phase-d/09 — Mode A decision session. Session & org context memory: close decisions on the write-back half of Phase C's retrieval loop. No code.
```

---

## Phases 2–4 — Remaining specs (decision-complete, ready for Mode B)

All three phases' key specs are ✅ **Built** (2026-08-25). Unless you're reopening decisions,
these are review baselines now. See [docs/constitution/specs/README.md](docs/constitution/specs/README.md)
for the full status table.

---

## Catalog Units — Next Work (no existing specs yet; need Mode A first)

**Phases are retired.** Pick from the [unit-catalog.md](docs/roadmap/unit-catalog.md) using one
of these strategies:

### Recommended entry points (small, independent, no declared chains)

**S1 — Roles & admin** *(prerequisite for the S1→S3→S6 chain)*
```
Refer to CLAUDE.md and runbook.md. Run the unit-catalog entry S1 (Roles & Admin) — Mode A decision session. Close decisions, write a spec-plan and tasks files under docs/constitution/specs/new-S1/. No code.
```

**P1 — Retire the anonymous local auth path** *(ADR 0032 defect; enables P2)*
```
Refer to CLAUDE.md and runbook.md. Run unit-catalog entry P1 — Mode A decision session for the P1 spec (Retire anonymous local auth). This closes an ADR defect where AGENT_MONITORING_AUTH_MODE=local still ships as default. No code.
```

**R2 — Publish the runtime distribution** *(plugin never published; blocks R1 builds)*
```
Refer to CLAUDE.md and runbook.md. Run unit-catalog entry R2 — Mode A decision session. Spec-plan and tasks for publishing the plugin and verified install. No code.
```

**D1 — Baseline object & Section entity** *(first of document layer; starts three chains)*
```
Refer to CLAUDE.md and runbook.md. Run unit-catalog entry D1 (Baseline object & Section entity) — Mode A decision session. Close decisions on stored versioned baseline, section records, ratification tracking. No code.
```

### Customer-driven units (start only when a signed org requests)

**A1 — Ticketing beyond ADO** (Jira, Linear)  
**A2 — Live incident ingestion** (PagerDuty, Sentry)  
**X1 — First external org connected & running** (onboarding milestone)

---

## How to write a new unit spec

1. Pick a unit from [unit-catalog.md](docs/roadmap/unit-catalog.md)
2. Create `docs/constitution/specs/<phase-or-track>/<NN-slug>/` matching the unit's name
3. Write `spec-plan.md` following the template at [phase-0/01/spec-plan.md](docs/constitution/specs/phase-0/01-guinea-pig-repo/spec-plan.md)
4. Follow Mode A (§2.2 in CLAUDE.md) to close decisions and write `tasks/` files
5. Update [specs/README.md](docs/constitution/specs/README.md) and [unit-catalog.md](docs/roadmap/unit-catalog.md) with the new spec

---

## Things you don't need to type — they're already in CLAUDE.md

One spec per session · never commit or push unasked · never add tests unasked · seam change means
stop and write an ADR · a closed decision is not a choice · every session appends to
`docs/status/<phase>-implementation-log.md` (or a new stream ledger for catalog units) and closes its docs loop before ending.

Test baseline as of 2026-08-29: `uv run pytest` → **81 passed** (unchanged).

---

## Stop the session if

- It writes code in a Mode A session
- It offers a settled decision as a fork
- It reports a checkpoint done without showing the command output
- It ends with code written but no log entry
- It wanders into a second spec
- A task file's Evaluation Criteria cannot be verified (note which, why, and stop)
