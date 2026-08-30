# Spec Plan: Infra Change Proposals (unit R7)

**Status:** `built` · 2026-08-30 · unit R7 · tests 189 → 212 · Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD7 + one seam decided mid-session ([ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md) — the SRE/Ops approver is an org-scoped `org_personas` slot, not a per-dossier claim; VD6 corrected: `approvals.type`, payload in `patch_data`). `ChangeProposal` (`cloud_ops/proposal.py`, `validate()` rejects shell-string / non-CLI / missing-`expected_check` commands) + `InfrastructureAgent.propose_change`; `agent-cli infra-propose` (read → propose → IaC check → optional **draft** PR via `github_pr.open_draft_pr` → `hosted_client.post_cloud_proposal`); `agent-cli infra-verify` + `cloud_ops/verify.run_expected_checks` (read-only, `pass｜fail｜unverified`, never a silent pass). Hosted: migration `0023_org_personas`, `POST｜GET /api/orgs/{id}/personas` (admin-only), `POST /api/cloud-proposals` → one `approvals` row `type="cloud_change"` assigned to the org SRE/Ops slot (earliest admin substitute), `POST /api/cloud-proposals/{id}/verification`, `GET /api/approvals/{id}`; approving runs nothing (no on-approve hook). `_HITL_ROWS["infrastructure"]=[11]`, HITL doc row 11, `map/0{1..5}` reconciled. **Unverified:** no real cloud/CI account (no customer read-only credential, phase-4/02 VD3) — all criteria stub-verified; no SPA screen for `org_personas` (routes only; `frontend-ux` follow-up); postgres `org_personas` helpers mirror sqlite but only sqlite runs in the suite.
**Phase:** B — platform hardening (unit R7, Track C, `deployment` stream)
**Inherits:** unit **R6** (`phase-b/21`) — `cloud_query.query_live_resources`, `InfrastructureAgent`, the read-only-by-construction boundary. Also `agent_core/integrations/github_pr.py` (draft-PR emission), `agent_monitoring` approvals + `approvals.assigned_to` (unit S2), `agent_core/hosted_client.py` (the `post_*` pattern).
**Boundary:** [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) + [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §2–§3 — **propose only**. The agent emits a plan + literal commands + (for IaC-declared resources) a draft-PR template patch, opens an approval gate assigned to the SRE/Ops persona, and stops. It never issues a mutating cloud call.

---

## Problem

R6 lets the Infrastructure agent *read and answer*. The vision's after-the-code half (and ADR 0057)
also wants it to *propose the fix* when a config change is wanted — but the platform must never
apply it. Today there is no artifact shape for "here is the change, here is exactly how a human
applies it, here is who signs off." R7 is that artifact + gate.

## Existing System Fit

**Reused:**

- **R6** — `cloud_query.query_live_resources` (the pre-proposal read), `InfrastructureAgent`.
- `agent_core/integrations/github_pr.py` — the draft-PR path already used by Code Correction /
  Feature Build. IaC template edits ride this, the platform's one sanctioned write path.
- `agent_monitoring` **approvals** + `approvals.assigned_to` (unit S2, `phase-b/14`) — the gate.
  `_require_assigned_or_substitute` (S3) — the SRE/Ops persona (or an admin substitute) is the
  approver.
- `agent_core/hosted_client.py::post_job` / `post_run` — the pattern for a new
  `post_cloud_proposal` (worker → hosted API, bearer PAT, ADR 0015/0060).
- `agent_core/agents/base.py`, `LLMClient`.

**Added:**

- `agent_core/agents/infra_change.py` **or** a method on `InfrastructureAgent` — produces a
  `ChangeProposal`.
- `agent_core/cloud_ops/proposal.py` — the `ChangeProposal` dataclass + serializer, and
  `expected_check` capture (shared with R8/R9).
- `agent-cli infra-propose --cloud <c> --change "<intent>" [--repo-path .] [--open-pr]`.
- The proposal + its gate persist as an **`approvals` row with `kind="cloud_change"`** carrying the
  proposal JSON in its payload (VD6) — no new table, no new route.

**Not touched:** any auto-apply path (there is none, and R7 adds none); R6's read adapters; the six
pre-Track-C agents.

## Decisions

Product-shape: **[ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)**
§2 (the instrumented terminal is the coding tool's terminal; the platform only ever reads), §3 (IaC
resources get a draft-PR patch **and** the commands).

### Verified Decisions

**VD1 — the `ChangeProposal` artifact.** Fields: `summary`, `rationale`, `risk` (free text +
`low|medium|high`), `commands: [{cloud, argv: [...], purpose}]` (the literal `az`/`gcloud`/`aws`
invocation — a list, never a shell string), `iac_patch` (a unified diff against a repo template
file, or null), `rollback` (commands or note), `expected_check: [{argv, expect}]` (read-only
verification the runtime runs **after** the human applies). Emitted as JSON **and** a rendered
Markdown block.

**VD2 — the human applies; the runtime watches (ADR 0061 §2).** The proposal's `commands` are for a
human to run in the coding tool's terminal. The runtime never runs a `commands[]` entry. It **does**
run every `expected_check[]` entry (read-only, VD3-of-R6 grep boundary applies) to confirm the
change landed and post the result back onto the gate. No hosted PTY, no `subprocess` of `az create`
anywhere in `agent_core/cloud_ops/` or the agent.

**VD3 — IaC-declared → draft PR + commands; click-ops → commands only (ADR 0061 §3).** The agent
checks whether the target resource appears in a repo IaC template (reuse `infra_audit`'s Bicep
discovery; Terraform detection is a `grep`-level check — full Terraform parsing is out of scope).
Declared ⇒ `iac_patch` is populated **and** `--open-pr` opens a **draft** PR via `github_pr.py`.
Not declared ⇒ `iac_patch` is null, `commands[]` only.

**VD4 — the gate is assigned to the SRE/Ops persona.** Creating a proposal opens one approval,
`assigned_to` resolved to the org's SRE/Ops slot (**org-scoped, per [ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)** —
see VD7; admin substitute per ADR 0045; auto-coverage per S6 does **not** apply — a cloud change is
not one of S6's three auto-covered gate types and `sre_ops` is not a `COVERED_AUTO_PERSONAS` value).
The proposal is `pending` until a human approves; approval does **not** apply anything — it records
that the plan is sanctioned to run.

**VD5 — worker → hosted API, never the reverse.** The proposal + gate are persisted by the
execution runtime calling the hosted API (`post_cloud_proposal`, bearer PAT), same shape as
`report-run` / `POST /api/jobs` ([ADR 0060](../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)).
The hosted app stores and displays; it never executes.

**VD6 — the proposal is an `approvals` row with `type="cloud_change"` (user, 2026-08-30; corrected
2026-08-30).** No new `approvals` table, no new `POST /api/cloud-proposals` route — the proposal
JSON (VD1 structure) is the approval's `patch_data` payload; the column is `approvals.type` (not
`kind`); `assigned_to` is the SRE/Ops slot (VD4 / VD7); `persona = 'sre_ops'`. It anchors to an
`infra-propose` run record (`start_run_record`, as `infra-audit` does) so it carries `tenant_id`
for org scoping. `post_cloud_proposal` POSTs to a hosted creation path with `type="cloud_change"`.
The dedicated-endpoint option was considered and rejected as a new surface to secure for no v1
benefit. **Note:** ADR 0063 §1 adds one *new* table — `org_personas` — for the SRE/Ops *assignment*
(not for the proposal); "no new table" in the original VD6 referred to the proposal payload only.

**VD7 — the SRE/Ops slot is org-scoped ([ADR 0063](../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md),
seam raised + decided 2026-08-30).** S3's persona assignment is per-dossier (`dossiers.claims_json`)
and a `cloud_change` proposal has no dossier, so the SRE/Ops approver lives in a new **`org_personas`**
table `(org_id, persona, user_id, assigned_by, assigned_at)`, one row per (org, persona), written by
a new admin-only `POST /api/orgs/{org_id}/personas` and read by `GET /api/orgs/{org_id}/personas`.
Gate creation resolves `assigned_to` from that row; with no row it falls back to the earliest org
admin and flags the approval as a substitute assignment (ADR 0045). A new
`_require_cloud_change_approver` gates approval (not the dossier-bound `_require_assigned_or_substitute`).

---

## Functional Behavior

```
agent-cli infra-propose --cloud azure --change "add a Storage account 'applogs' with 30-day retention" --repo-path . --open-pr
  → cloud_query read (current state)                         [read-only]
  → InfrastructureAgent → ChangeProposal (VD1)
  → is 'applogs' storage IaC-declared?  (Bicep/Terraform grep)
       yes → iac_patch populated; --open-pr → draft PR via github_pr.py
       no  → commands[] only
  → post_cloud_proposal(...) → hosted: proposal stored + approval opened, assigned_to SRE/Ops
  → print the Markdown block + "run these in your terminal; I will verify"
  ── STOP. Human runs commands[]. Runtime runs expected_check[]. Result posted to the gate. ──
```

## Contracts

The platform issues only read calls (the pre-read and `expected_check`). Every mutating command is
text for a human. The one write the platform performs is a **draft** PR against repo code — the
existing sanctioned path, human-merged.

## Risks & Open Questions

- **Hosted persistence** — settled (VD6): an `approvals` row with `kind="cloud_change"`, no new
  route or table.
- **Terraform detection is shallow** — a `grep` for the resource name in `*.tf`. A false negative
  just means "commands only" (safe). A full HCL parser is a separate unit.
- **`expected_check` can be wrong** — if the check is mis-specified the gate shows "unverified", not
  a false "applied". Never infer success from the absence of an error.
- **D4 overlap** — none. The gate here is an operational sanction to run a plan; D4's §07 sign-off
  is a ratification of the Deployment View document. Different objects (ADR 0057 Consequences).

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | Propose-only; the runtime never runs a mutating command; grep-enforced (VD2) |
| **Repo Fit** | IaC edits ride the existing draft-PR path; the gate reuses S2/S3 `assigned_to` |
| **Simplicity** | One artifact shape, reused by R8/R9; no PTY, no auto-apply, no new agent if a method suffices |

## Start here

| You are on | Read | It ends with |
|---|---|---|
| **`tasks/01`** | this plan's *Decisions*; R6's `InfrastructureAgent`; `github_pr.py`; `approvals` + `assigned_to` (S2/S3); `hosted_client.post_job` | `ChangeProposal` + `agent-cli infra-propose`; IaC-patch detection + draft-PR; the proposal/gate hosted persistence |
| `tasks/02` | `tasks/01` output; ADR 0061 §2 | `expected_check` capture loop; the read-only grep test extended to `cloud_ops/`; README "instrumented terminal" doc; map rows |

## Review Notes

- **The runtime must never run a `commands[]` entry.** A reviewer greps `agent_core/cloud_ops/` and
  `agent_core/agents/infra_change.py` (or the `InfrastructureAgent` propose method) for
  `subprocess`, `os.system`, `Popen`, `boto3.*create`, `az `, `gcloud `, `aws ` — the only shell-outs
  allowed are `expected_check` read-only calls, and those go through the R6 read adapters, not a raw
  CLI. If a "just apply it for them" convenience appears, that is the regression this unit exists to
  prevent (ADR 0057).
- **`commands` is a list of argv, not a string** — no `shell=True` anywhere, no string
  interpolation of user intent into a command line.
- **Approval ≠ application.** Approving the gate must not trigger anything. If `tasks/01` wires an
  "on approve → run" hook, stop.
- **Draft PR only** — `github_pr.py` with `draft=True`; never a direct push, never auto-merge.
- **S6 auto-coverage does not silently cover a cloud gate** — VD4. The gate stays `pending` for a
  human unless an admin has explicitly extended auto-coverage to it.
