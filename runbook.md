# Runbook — what to start next

`CLAUDE.md` carries the process. This file carries the **order**: which unit to pick, which spec and
task file it maps to, and whether it needs a decision session (Mode A) or is ready to build (Mode B).

Copy one prompt into a fresh session. One spec per session. Work top to bottom.

**Authority for build status is [`docs/constitution/specs/README.md`](docs/constitution/specs/README.md)**
— if this file and that table ever disagree, the table wins and this file is stale.

Updated 2026-08-29 — reconciled against `specs/README.md`, the phase-b/phase-d implementation logs,
and the unit catalog. Latest: **P5 (`phase-d/09`) — `tasks/01`+`tasks/02` built 2026-08-24 but the
session machinery had no opener; unit P5 Mode A (2026-08-29) closed D7–D10 ([ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md))
— a session binds 1:1 to a Feature Dossier, digest is a two-stage write. `tasks/03` written; now §1
(Mode B) — ⏳ IN PROGRESS in a parallel session since 2026-08-29, do not pick up.** P3 (`phase-d/05`) stays in §3 (built + verified 2026-08-26). Earlier: **phase-d/10 (unit D1) — all three task files built & verified
2026-08-29 (ADRs 0047/0048; pytest `145`); D1 is COMPLETE** — `tasks/03` (deriver + input-gate),
`tasks/01` (schema + ingest + onboarding 01/03/12), `tasks/02` (dossier 11/10, `section_ratification`
gate + invariant guard, `GET …/baseline` routes, SPA panel). Postgres + live-model stub-verified only.
phase-b/11
(P6) fully built (`tasks/01`–`03`). P4 (`phase-d/08` `tasks/02`) built & verified 2026-08-24.

**Test baseline: `uv sync --extra dev --extra monitoring && uv run pytest` → 145 passed (D1 tasks/02 added the ratify-invariant guard test 2026-08-29).**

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
| **P5** | `phase-d/09` — Session & Org Context Memory | `tasks/03` | **⏳ IN PROGRESS in a parallel session (started 2026-08-29) — do not pick up.** [ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) + Verified Decisions D7–D10. `tasks/01`+`tasks/02` built & verified 2026-08-24 (session entity, digest writer, bridge indexing, retrieval into Product Understanding, UI, review flow). **`tasks/03`** wires the trigger: `sessions.dossier_id`/`input_digest` columns + migration; open a session in `api_open_dossier`, close it on the dossier-close path, link the dossier's runs; the `write-session-digest` job (deterministic Stage 1 at close, input-gated LLM re-draft Stage 2, fail-open). No retrieval/UI changes. |
| **S3** | `phase-b/15` — Persona Slot Assignment per Feature | `tasks/01`, `tasks/02` | [ADR 0050](docs/decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md) + Verified Decisions VD1–VD8. Second link of S1→S3→S6. Replaces self-service persona claiming with admin assignment (reuses `dossiers.claims_json`, **no migration**); deletes `POST /api/dossiers/{id}/claim`. Builds the tier-1b admin-substitute flow (unenforced, inferred flag). `tasks/01` = backend (`POST .../assignments`, `_require_assigned_or_substitute`, delete claim path); `tasks/02` = `Dossier.tsx` assignee `<select>` + "(substitute)" marker. |
| _(then)_ | — | — | **P6 / `phase-b/11` fully built 2026-08-29** (moved to §3). P4 / `phase-d/08` built 2026-08-24. After these, pick the next unit from §2 (Mode A). |

Prompt seed (fill the blanks):
```
Refer to CLAUDE.md and runbook.md. Mode B implementation session for <unit> — spec <phase>/<NN>, task file <tasks/NN>. Read the spec's Start here + Review Notes and the task's Before-you-start block. Record the pytest baseline (145 passed) before the first edit. Implement and verify per checkpoint. Close the docs loop and append to the implementation log.
```

---

## 2. Needs a decision session first — Mode A (no `tasks/` yet)

Write `spec-plan.md` + `tasks/` under `docs/constitution/specs/`. **No code.**

### Tier 1 — unblocked, high value

**P3 (`phase-d/05`) is built and verified** (2026-08-26). **P5 (`phase-d/09`) is now Mode B (§1)** —
its Mode A ran 2026-08-29 ([ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)):
`tasks/01`+`tasks/02` were built 2026-08-24 but the session machinery had no opener; `tasks/03` closes
that. **D1 (`phase-d/10`) is complete as of 2026-08-29** (§3). Open Phase D Mode-B work: P5
(`phase-d/09` `tasks/03`). D3/D4/D5 (Tier 3) are now unblocked on the D1 side.

| Unit | Target spec dir | What it decides |
|---|---|---|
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
| **P4** | `phase-d/08` — Notification & Async Approval Surface | 2026-08-24, both task files. `tasks/01` = per-org email, recipients, notify-and-link; `tasks/02` = digest scheduler, PR rejection write-back (ADR 0013), notification-preferences UI. Spec-plan Status: complete for v1 scope (steps 5–6 permanently out of scope per D1). |
| **P6** | `phase-b/11` — Cost, Token & Prompt-Version Telemetry | 2026-08-29, all 3 tasks, `142 passed`. Alembic `0016`; SDK real cost+tokens from `ResultMessage`, legacy tokens-only, native null + `POST /api/runs` passthrough; `prompt_hash` on the four LLM-calling primaries; `GET /api/stats.total_cost_usd` + `RunDetail.tsx` + Activity "Total spend". ADR 0046. **Owed:** one live-model end-to-end run (no credentials in the build env). |
| **P3** | `phase-d/05` — Command Center: Multi-Run Fleet View | Decisions closed 2026-08-24 (D2 = SSE, D3 = defer mid-run feedback; no new ADR). `tasks/01` (unified `/api/activity` feed + `unified_status`) + `tasks/02` (SSE `/api/activity/stream`, `Activity.tsx` replacing `Dashboard`+`RunList`, row Pause/Resume/Cancel, persisted view state, ⌘K palette) built 2026-08-24; four live-browser criteria verified 2026-08-26 via bootstrapped Playwright. Spec-plan Status: "Spec complete, no open work." |
| **D1** | `phase-d/10` — The Baseline Object & the `Section` Entity | **Complete 2026-08-29** — all three task files built & verified, `145 passed`. `baseline_sections` (Alembic `0017`/`0018`), `BaselineDeriver` input-gated LLM pass, onboarding derives 01/03/12 (LLM hard-fail per D11), `cmd_open_dossier` derives 11/10 best-effort, `section_ratification` `approvals` gate (app-level, no migration) as the sole path to `ratified` with a version-match guard + a `409` on a stale gate, `upsert_baseline_section(status=…)` guard test, `GET …/baseline[/{section}]` routes, `Settings.tsx::BaselinePanel` (display-only). Postgres + live-model stub-verified only. ADRs 0047 + 0048. Unblocks D3/D4/D5. |
| **P5** | `phase-d/09` — Session & Organizational Context Memory | **Partial.** D1–D6 closed 2026-08-24; `tasks/01` (session entity, digest writer, bridge indexing) + `tasks/02` (retrieval into Product Understanding, UI, review flow) built and verified 2026-08-24. **The machinery had no opener** — D7–D10 closed 2026-08-29 ([ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)): session binds 1:1 to a Feature Dossier; two-stage digest. **`tasks/03` is in §1 (Mode B) — not yet built.** `AGENT_REPO_ROOT` single-repo seam stays (D10). |

Mode A is **already closed** for **P6** (`phase-b/11`, ADR 0046) and the unit is now **fully built**
(`tasks/01`–`03`, 2026-08-29). **Unit D1** (`phase-d/10`, ADRs 0047 + 0048) is **complete as of 2026-08-29** — all three task files
built and verified (`145 passed`); see §3.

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
