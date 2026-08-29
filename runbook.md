# Runbook — what to paste into each new session

Copy one row's prompt into a fresh session. Work top to bottom. That's the whole file.

`CLAUDE.md` carries the process; this carries the order. Updated 2026-08-29 — reconciled against
`docs/status/phase-d-implementation-log.md`, every spec's own Status line, and the code. The earlier
2026-08-29 revision of this file was wrong about Phase D (see "Correction" below).

### Thinking effort (set on the session before you paste)

Each paste below is its own session. Pick effort from the prompt kind, not from habit.

| Session you are pasting | Effort | Why |
|---|---|---|
| Any **Mode A** prompt (`decision session` … `No code`) | **high** | Open decisions; guessing here encodes into `tasks/` |
| A Mode B prompt against a spec whose Mode A is done and whose task file has evaluation criteria | **medium** | The task file is the worklist; still run pytest and close the docs loop |

Do not drop verification because effort is medium. If a Mode B session hits a seam, an open decision,
or a closed decision offered as a fork, stop and treat it as high (or go back to Mode A).

---

## Correction — what the last runbook edit got wrong

The 2026-08-29 Haiku pass claimed phase-d/07 was mid-task (steps 1–3 of 3) and listed phase-d/08
`tasks/02` and phase-d/09 as unbuilt. **All of that is wrong.** The implementation log, each spec's
own Status line, and the shipped code all agree:

**Phase D specs 01–09 are all built and verified** (01–04 on 2026-08-23; 05, 06, 07, 08, 09 on
2026-08-24; 05's four live-browser criteria re-verified 2026-08-26). There is no remaining Mode B
work anywhere in Phase D.

⚠️ **`docs/constitution/specs/README.md` (reviewed 2026-08-28), `CLAUDE.md` §2.4/§8, and
`docs/roadmap/unit-catalog.md`'s P3/P4/P5 entries are also stale** — they still show phase-d/05,
phase-d/08 `tasks/02`, and phase-d/09 as unbuilt. The 2026-08-28 review corrected phase-3/04,
phase-3/05 and phase-b/10 but missed the phase-d/05/07/08/09 sessions from 2026-08-24. Those docs
need the same reconciliation (a `/product-change` session — see the last section here).

**Test baseline as of 2026-08-29: `uv run pytest` → 122 passed.** (The runbook previously said 81 —
that was phase-d/01's baseline, long superseded.)

---

## What is actually left

Nothing has `tasks/` files written and unbuilt. **Every remaining item needs a Mode A decision
session first** (write `spec-plan.md` + `tasks/` under `docs/constitution/specs/`), then Mode B.
Pick from `docs/roadmap/unit-catalog.md`; the unit IDs below are its IDs.

### Tier 1 — unblocked, high value, start any of these

**P1 — Retire the anonymous local auth path** — ✅ **shipped 2026-08-29** (phase-b/12, three task
files). The `local` no-login mode is deleted from the code, Auth0 is the identity provider
([ADR 0043](docs/decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)), and
`app.vyomgrid.com` is cut over: anonymous `/api/*` → `401`, `/auth/login` → Auth0. **Operator
heads-up: this stack now refuses to boot without OIDC config** (issuer + client id + client secret +
≥32-byte session secret) — a bad App Service config fails the deploy rather than serving unauthed.

**P2 — Native skill runs reach run history** *(the most-used path is the least observed; ADR 0032)*
— decisions closed 2026-08-29 ([phase-b/13](docs/constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md),
[ADR 0044](docs/decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)),
Mode B. **task 01** (`POST /api/runs` ingest endpoint) and **task 02** (`agent-cli report-run` +
fail-open spool) built 2026-08-29; **task 03** (wire the four SKILL.md files) is next.

*Native-run reporting (task 02).* Set two env vars to opt a machine in:
- `AGENT_PLATFORM_API_URL` — e.g. `https://app.vyomgrid.com`
- `AGENT_PLATFORM_PAT` — a PAT minted from the web app's Settings screen (same as the VS Code extension)

Both unset ⇒ native runs spool silently to `~/.agent-platform/spool/runs.jsonl` and never reach the
backend. With them set, reporting is fail-open: a network/auth failure spools the record and the skill
still exits `0`; the next `agent-cli report-run` flushes the spool oldest-first. To force a flush
without reporting a new run: `agent-cli report-run --flush-only`. **To clear a stuck spool:**
`rm ~/.agent-platform/spool/runs.jsonl` (the spool self-caps at 500 records / 5 MB, dropping oldest).

**S1 — Roles & admin** *(phase-b/10; first link of the S1→S3→S6 chain; prerequisite for the whole
stakeholder graph)*
```
Refer to CLAUDE.md and runbook.md. Run unit-catalog entry S1 (Roles & Admin) — Mode A decision session. phase-b/10's "second real approver" gate was passed by ADR 0037. Close decisions, write spec-plan + tasks under docs/constitution/specs/. No code.
```

**D1 — Baseline object & `Section` entity** *(first link of three document-layer chains: D1→D3,
D1→D4, D1→D5)*
```
Refer to CLAUDE.md and runbook.md. Run unit-catalog entry D1 (Baseline object & Section entity) — Mode A decision session. Close decisions on the stored versioned baseline, per-section records, observed-vs-ratified status, ratified_against_version. Extends phase-d/06. No code.
```

**R2 — Publish the runtime distribution** *(the plugin has never been published; also why R1's build
systems can't resolve dependencies)*
```
Refer to CLAUDE.md and runbook.md. Run unit-catalog entry R2 — Mode A decision session. Spec-plan + tasks for publishing the plugin/package and verifying install-and-run on a machine with no local checkout. No code.
```

### Tier 2 — unblocked, take after Tier 1

| Unit | What | Prompt seed |
|---|---|---|
| **R1** | Deploy packaging for Azure/GCP/AWS together (splits into 3 sessions — manifest, bundles, live deploy) | `Run unit-catalog entry R1 — Mode A decision session.` |
| **R3** | Make all three cloud adapters enqueue instead of run inline (GitHub PR webhook already does) | `Run unit-catalog entry R3 — Mode A decision session.` |
| **P6** | Cost, token & prompt-version telemetry (phase-b/11; blocks eval work beyond fixture replay) | `Run unit-catalog entry P6 — Mode A decision session.` |
| **P7** | Reconcile the multi-tenant registry — is phase-1/08's JSON store superseded by hosted `organizations`? (likely Mode A only) | `Run unit-catalog entry P7 — Mode A decision session.` |
| **A4** | Automatic eval gate — the harness exists, nothing runs it, so prompt changes ship unverified | `Run unit-catalog entry A4 — Mode A decision session.` |
| **X2** | One live end-to-end run, real repo + real model (closes open rows in phase-0/01, phase-0/06, phase-1/03, phase-2/01, phase-2/02) | Not a code session — a validation run. |

### Tier 3 — chained (do the first link first)

- **Document layer:** after **D1** → **D2** (correspondence edges — independent of D1, can also go
  first), **D3** (staleness propagation — needs D1+D2), **D4** (release sign-off — needs D1), **D5**
  (vision section for greenfield — needs D1).
- **Stakeholder graph:** after **S1** → **S3** (persona slot assignment), **S6** (coverage fallback —
  needs S3). Independent of S1: **S2** (`assigned_to` + per-person queue), **S4** (recommendations as
  a record type), **S5** (queue aging / urgency-with-reason).

### Customer-driven — start ONLY when a signed org asks (ADR 0033 as amended)

- **A1** — Ticketing beyond ADO (Jira, Linear). `phase-2/03` inherits.
- **A2** — Live incident ingestion (PagerDuty, Sentry). `phase-3/03` inherits.
- **X1** — First external org connected & running (onboarding milestone, not a code session).

### On hold

- **A3 / phase-3/04** — Prod UX error digest. Needs a real production app with real traffic to be
  worth anything. Reopening restarts Mode A at Decision 2 (Decision 1 closed 2026-08-24).

---

## How to write a new unit spec

1. Pick a unit from [unit-catalog.md](docs/roadmap/unit-catalog.md).
2. Create `docs/constitution/specs/<track-or-phase>/<NN-slug>/` matching the unit's name.
3. Write `spec-plan.md` following the template at
   [phase-0/01/spec-plan.md](docs/constitution/specs/phase-0/01-guinea-pig-repo/spec-plan.md).
4. Follow Mode A (§2.2 in CLAUDE.md) to close decisions and write `tasks/` files.
5. Update [specs/README.md](docs/constitution/specs/README.md) and
   [unit-catalog.md](docs/roadmap/unit-catalog.md) with the new spec.

---

## First, though — a `/product-change` session to fix the stale index

Before scheduling new work, one docs-lane session should reconcile the 2026-08-28 authority docs
with the phase-d 2026-08-24/26 implementation sessions:

```
Refer to CLAUDE.md and runbook.md. /product-change — reconcile docs/constitution/specs/README.md, CLAUDE.md §2.4 and §8, and docs/roadmap/unit-catalog.md (P3/P4/P5 and the spec-mapping table) with the phase-d implementation log: phase-d/05, 07, 08 (tasks/02) and 09 are all built and verified (2026-08-24, 05 re-verified 2026-08-26). No code. Append a dated entry to the relevant status ledgers.
```

---

## Things you don't need to type — they're already in CLAUDE.md

One spec per session · never commit or push unasked · never add tests unasked · seam change means
stop and write an ADR · a closed decision is not a choice · every session appends to the right
`docs/status/` ledger and closes its docs loop before ending.

---

## Stop the session if

- It writes code in a Mode A session
- It offers a settled decision as a fork
- It reports a checkpoint done without showing the command output
- It ends with code written but no log entry
- It wanders into a second spec
- A task file's Evaluation Criteria cannot be verified (note which, why, and stop)
