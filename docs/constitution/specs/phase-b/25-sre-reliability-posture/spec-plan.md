# Spec Plan: SRE Reliability-Posture Digest (unit R10)

**Status:** `decisions-closed` · 2026-08-30 · unit R10 · Mode A closed ([ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD4); `tasks/01`–`02` written, ready to schedule
**Phase:** B — platform hardening (unit R10, Track C, `deployment` stream)
**Inherits:** unit **R6** (`phase-b/21`) — `cloud_query` / `InfrastructureAgent` inventory + drift; unit **R8** (`phase-b/23`) — `pipeline_query` / `DevOpsAgent` pipeline runs. Also `phase-4/01` (architecture-compliance audit → §11 Risks input), `agent_core/agents/incident_learning.py` (incident history, if present), `create_audit_report`.
**Boundary:** [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1 — the SRE agent is a **problem-finder**. It surfaces reliability problems and release-risk posture; it **proposes no remediation** — no `commands[]`, no `ChangeProposal`, no gate of its own. Feeds unit **D4** (§11 sign-off).

---

## Problem

[ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
splits Track C into two solution-proposers (Infrastructure, DevOps) and one problem-finder (SRE).
The SRE half has no code. Its job: pull together what R6, R8 and the architecture audits already
know into one **reliability-posture digest** — what is at risk, what changed, what to check before a
release — and stop there. The fix is someone else's (Infrastructure / DevOps propose it; a human
applies it); the sign-off is D4's.

## Existing System Fit

**Reused:**

- **R6** — `run_live_inventory` / `run_live_drift_check` (drifted / missing resources are risk
  signals).
- **R8** — `pipeline_query.recent_runs` (failed / flaky / stale pipeline runs are risk signals).
- `phase-4/01` architecture-compliance audit — its findings are §11 Risks input.
- `agent_core/agents/incident_learning.py` — past incidents, if the org has them, as posture context.
- `agent_core/agents/base.py`, `LLMClient`, `registry.py` (auto-discovers `agent_core/agents/sre.py`).
- `monitoring_db.create_audit_report(kind=…)` — the digest persists as a run type in Activity.

**Added:**

- `agent_core/agents/sre.py::SREAgent(BaseAgent)` — consumes the above signals, emits a
  reliability-posture digest. No proposal, no command.
- `agent_core/sre_digest.py` — the deterministic signal-collection pass (which reads to run, how to
  assemble the input) feeding `SREAgent`.
- `agent-cli sre-digest [--cloud <c>] [--system <s>] [--repo-path .]`.
- `claude_plugin/skills/sre/SKILL.md` + `docs/architecture/blocks/sre.md`.

## Decisions

Product-shape: **[ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)**
§1 (SRE = problem-finder; the SRE agent and the SRE/Ops persona coexist — the agent drafts, the
persona ratifies §07/§11 and approves R7–R9 gates).

### Verified Decisions

**VD1 — the SRE agent proposes nothing.** Its output is a digest: `## Reliability Posture`,
`## Risks` (each with a signal source and a severity), `## Check Before Release`. It never emits a
`commands[]`, a `ChangeProposal`, an `iac_patch`, or a gate. Where a fix is obvious, it says
"Infrastructure/DevOps can propose a change here" — it does not propose it. Grep-enforced (Review
Notes).

**VD2 — the digest lands in Activity, not Inbox.** `create_audit_report(kind="reliability")` — a
run type. It is **not** an approval and does **not** open a gate. (The gate that consumes this is
D4's §11 sign-off, built by D4.)

**VD3 — signal sources are what already exists; missing sources are noted, not fatal.** If the org
has no connected cloud, R10 runs on pipeline + architecture-audit signals alone and says the cloud
view is absent (D1's "record as absent, not an error"). Same for pipelines, incidents.

**VD4 — the D4 wiring is a documented seam, not built here.** The digest's `## Risks` section is the
release-readiness content D4's SRE/Ops sign-off ratifies as §11. R10 writes the seam doc; D4 builds
the sign-off object that reads it. R10 ships and is useful before D4 exists.

---

## Functional Behavior

```
agent-cli sre-digest --cloud aws --system github --repo-path .
  → sre_digest.collect_signals():
       R6:  run_live_inventory + drift            (skip if no cloud)   [read-only]
       R8:  recent_runs across pipelines          (skip if no CI)      [read-only]
       phase-4/01: latest architecture-audit findings
       incident_learning: recent incidents        (skip if none)
  → SREAgent.execute → posture digest (Risks with source + severity; no remediation)
  → create_audit_report(kind="reliability")  → Activity
  ── no gate, no commands, no proposal ──
```

## Contracts

Read-only everywhere. The SRE agent never writes to a cloud, a repo, or the approvals table. Its
one persisted output is an `audit_reports` row.

## Risks & Open Questions

- **Overlap with `phase-4/01`** (architecture-compliance audit → §11) — `phase-4/01` audits the
  codebase against the architecture doc; R10 assembles *operational* reliability signal (live drift,
  pipeline health, incidents) into the same §11 target. R10 **consumes** `phase-4/01`'s output, it
  does not replace it.
- **Severity is the agent's judgement** — acceptable for a digest a human ratifies (ADR 0035);
  there is no deterministic severity score and none is promised.
- **D4 not built** — R10's digest is standalone-useful (an Activity run type) until D4 wires the
  §11 sign-off to it.

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | Read-only; proposes nothing; no gate, no command (VD1) |
| **Agents draft, humans ratify** (§6.3, ADR 0035) | SRE agent drafts the posture; the SRE/Ops persona ratifies it in D4 |
| **Simplicity** | One agent + one deterministic collector + one CLI verb; reuses R6/R8/phase-4 reads |

## Start here

| You are on | Read | It ends with |
|---|---|---|
| **`tasks/01`** | this plan's *Decisions*; R6 `run_live_inventory`/drift; R8 `pipeline_query`; `phase-4/01` audit output; `incident_learning.py` | `sre_digest.collect_signals`; `SREAgent`; `agent-cli sre-digest`; Activity persistence; skill + block + registry |
| `tasks/02` | `tasks/01` output; unit **D4** entry in `unit-catalog.md`; product-vision §6.4 | the D4 §11 seam doc; the grep test proving the SRE agent emits no remediation; catalog + map reconciliation |

## Review Notes

- **The SRE agent must emit no remediation.** A reviewer greps `agent_core/agents/sre.py` +
  `sre_digest.py` for `ChangeProposal|commands|iac_patch|az |gcloud |aws |post_cloud_proposal|
  create_approval` — **no match**. If a helpful "and here's the fix" `commands[]` creeps in, that is
  the boundary violation this unit is defined to avoid (ADR 0061 §1).
- **No gate.** `sre-digest` opens no approval and `create_audit_report`s only. If `tasks/01` wires
  an SRE approval, stop — the §11 gate is D4's.
- **Missing signals are `absent`, not errors** (VD3, D1's rule) — no cloud connected must not crash
  `sre-digest`.
- **Do not rebuild `phase-4/01`** — consume its latest `audit_reports` row, don't re-run the
  architecture audit inside R10.
