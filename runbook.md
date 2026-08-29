# Runbook — what to start next

`CLAUDE.md` carries the process. This file carries the **order**: which unit to pick, which spec and
task file it maps to, and whether it needs a decision session (Mode A) or is ready to build (Mode B).

Copy one prompt into a fresh session. One spec per session. Work top to bottom.

**Authority for build status is [`docs/constitution/specs/README.md`](docs/constitution/specs/README.md)**
— if this file and that table ever disagree, the table wins and this file is stale.

Updated 2026-08-29 — reconciled against `specs/README.md`, the phase-b/phase-d implementation logs,
and the unit catalog.

**Test baseline: `uv sync --extra dev --extra monitoring && uv run pytest` → 140 passed.**

---

## Thinking effort (set it before you paste)

| Prompt kind | Effort |
|---|---|
| Mode A — decision session (ends at ADRs + `tasks/` files, no code) | **high** |
| Mode B — implementation against a spec with `tasks/` files and evaluation criteria | **medium** |

Never drop verification because effort is medium. If a Mode B session hits a seam, an open decision,
or a closed decision offered as a fork — stop and treat it as high.

---

## 1. Ready to build now — Mode B (decisions closed, `tasks/` written)

| Unit | Spec (phase / subsection) | Task files | Notes |
|---|---|---|---|
| **P6** | `phase-b/11` — Cost, Token & Prompt-Version Telemetry | `tasks/01`–`03` | ADR 0046. Additive nullable columns, **Alembic `0016`**. SDK-engine runs get cost+tokens; legacy gets tokens only; native gets nulls. Eval engine stays OUT. |
| **D1** | `phase-d/10` — The Baseline Object & the `Section` Entity | `tasks/01`–`02` | ADR 0047. **Alembic `0017`**. Per-section content-hash versioning; on-demand ratification via `approvals`; 5 agent-derived sections. First link of D1→D3 / D1→D4 / D1→D5. |
| **P4** | `phase-d/08` — Notification & Async Approval Surface | `tasks/02` | `tasks/01` is done (per-org email, notify-and-link). `tasks/02` = digest + PR rejection write-back + preferences UI. |

Prompt seed (fill the blanks):
```
Refer to CLAUDE.md and runbook.md. Mode B implementation session for <unit> — spec <phase>/<NN>, task file <tasks/NN>. Read the spec's Start here + Review Notes and the task's Before-you-start block. Record the pytest baseline (140 passed) before the first edit. Implement and verify per checkpoint. Close the docs loop and append to the implementation log.
```

---

## 2. Needs a decision session first — Mode A (no `tasks/` yet)

Write `spec-plan.md` + `tasks/` under `docs/constitution/specs/`. **No code.**

### Tier 1 — unblocked, high value

| Unit | Target spec dir | What it decides |
|---|---|---|
| **P3** | `phase-d/05` — Command Center fleet view | Multi-run view over the built orchestrator. Old blocker (nothing enqueues) closed 2026-08-28. |
| **P5** | `phase-d/09` — Session & Organizational Context Memory | Phase C reads docs into a run; nothing writes back. Decide the write-back + storage shape. |
| **S3** | `phase-b` — Persona slot assignment per feature | Second link of S1→S3→S6. S1 (`phase-b/10`) shipped, so this is now unblocked. |
| **R2** | new spec dir | Publish the plugin/runtime distribution — it has never been published; verify install-and-run on a machine with no checkout. |

### Tier 2 — unblocked, take after Tier 1

| Unit | What |
|---|---|
| **R1** | Deploy packaging for Azure/GCP/AWS together (splits into 3 sessions: manifest, bundles, live deploy). |
| **R3** | Make all three cloud adapters enqueue instead of run inline (GitHub PR webhook already does). |
| **P7** | Reconcile the multi-tenant registry — is `phase-1/08`'s JSON store superseded by hosted `organizations`? (likely Mode A only) |
| **A4** | Automatic eval gate — the harness exists, nothing runs it, so prompt changes ship unverified. |
| **S4** | Recommendations as a distinct record type (independent of S3). |
| **S5** | Queue aging / colour bands / urgency-with-a-stated-reason (independent of S3). |
| **D2** | Correspondence edges — independent of D1, can go before it. |

### Tier 3 — chained, do the first link first

- **Document layer:** **D3** staleness propagation (needs D1 + D2) · **D4** release sign-off (needs D1)
  · **D5** vision section for greenfield (needs D1).
- **Stakeholder graph:** **S6** persona coverage fallback (needs S3).

Prompt seed:
```
Refer to CLAUDE.md and runbook.md. Mode A decision session for unit-catalog entry <unit>. Read the phase's decisions-required.md, 90-spec-synthesizer.md, 99-execution-enforcement.md, and every ADR the area links. Interrogate progressively, record each answer where the spec says (ADR or Verified Decisions), then write spec-plan + tasks/ in dependency order. No code. Open by telling me which decisions you can close from existing ADRs and which need my answer.
```

### Customer-driven — start ONLY when a signed org asks (ADR 0033 as amended)

- **A1** — Ticketing beyond ADO (Jira, Linear). `phase-2/03` inherits.
- **A2** — Live incident ingestion (PagerDuty, Sentry). `phase-3/03` inherits.
- **X1** — First external org connected & running (onboarding milestone, not a code session).
- **X2** — One live end-to-end run, real repo + real model (validation run, not a code session).

### On hold

- **A3 / `phase-3/04`** — Prod UX error digest. Needs a real production app with real traffic.
  Reopening restarts Mode A at Decision 2 (Decision 1 closed 2026-08-24).

---

## 3. Already done — don't re-open these

| Unit | Spec | Shipped |
|---|---|---|
| **P1** | `phase-b/12` — Retire the anonymous local auth path | 2026-08-29. `local` no-login mode deleted; Auth0 is IdP (ADR 0043); `app.vyomgrid.com` cut over — anonymous `/api/*` → 401. **Stack now refuses to boot without OIDC config.** |
| **P2** | `phase-b/13` — Native skill runs reach run history | 2026-08-29, all 3 tasks. `POST /api/runs` bearer-PAT ingest + `agent-cli report-run` + fail-open spool `~/.agent-platform/spool/runs.jsonl`; all four SKILL.md wired (plugin `0.5.0`). ADR 0044. |
| **S1** | `phase-b/10` — Roles & admin | 2026-08-29, all 3 tasks, 137 passed. Binary `admin｜member` on `org_members` (migration `0014`); gates config-mutation routes only; earliest member = admin; admin is first substitute approver (recorded, not enforced). ADR 0045. |
| **S2** | `phase-b/14` — `assigned_to` + per-person queue | 2026-08-29, 140 passed. `approvals.assigned_to` (migration `0015`); resolved from `claims_json` at gate creation + backfilled on claim; `GET /api/approvals?assigned_to=me`. No SPA change. |

Mode A is also **already closed** for **P6** (`phase-b/11`, ADR 0046) and **D1** (`phase-d/10`, ADR
0047) — both are in section 1 above, ready for Mode B.

> The authority docs (`specs/README.md` reviewed 2026-08-28, `CLAUDE.md` §2.4/§8,
> `unit-catalog.md`) still describe some of the 2026-08-29 work as unbuilt. A `/product-change`
> session should reconcile them:
> ```
> Refer to CLAUDE.md and runbook.md. /product-change — reconcile specs/README.md, CLAUDE.md §2.4/§8 and unit-catalog.md with the phase-b implementation log for 2026-08-29: P1 (phase-b/12), P2 (phase-b/13), S1 (phase-b/10) and S2 (phase-b/14) are all built and verified; Mode A is closed for P6 (phase-b/11) and D1 (phase-d/10). No code. Append dated entries to the relevant status ledgers.
> ```

---

## 4. How to write a new unit spec (Mode A output)

1. Pick the unit from [unit-catalog.md](docs/roadmap/unit-catalog.md).
2. Create `docs/constitution/specs/<phase>/<NN-slug>/` matching the unit's name.
3. Write `spec-plan.md` from the template at
   [phase-0/01/spec-plan.md](docs/constitution/specs/phase-0/01-guinea-pig-repo/spec-plan.md).
4. Follow Mode A (CLAUDE.md §2.2): close every *Decisions Required* row, then write `tasks/` files
   in dependency order — each with a ⚠️ Before-you-start block, explicit Steps, and measurable
   Evaluation Criteria.
5. Update [specs/README.md](docs/constitution/specs/README.md) and
   [unit-catalog.md](docs/roadmap/unit-catalog.md).

---

## 5. Already in CLAUDE.md — you don't need to type it

One spec per session · never commit/push unasked · never add tests unasked · a seam change means
stop and write an ADR · a closed decision is not a choice · every session appends a dated
`docs/status/` entry and closes its docs loop before ending.

---

## 6. Stop the session if

- It writes code in a Mode A session.
- It offers a settled decision as a fork.
- It reports a checkpoint done without showing the command output.
- It ends with code written but no implementation-log entry.
- It wanders into a second spec.
- A task file's Evaluation Criteria cannot be verified (note which, why, and stop).
