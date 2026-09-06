# Task 05 — the `cloud_change` gate: Infrastructure produces the `deployment_view`, DevOps admits it, SRE gets neither

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D13 · **Governing ADR:** [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §6 · **Migration:** none · **Session:** B3 (with `06`)

## ⚠️ Before you start

- **`tasks/01`–`04` must be built and verified.** This task adds the last consumer.
- Read ADR 0103 **§6**. Read [ADR 0057](../../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
  (read-and-propose; the org IAM is the write gate) and
  [ADR 0061](../../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
  §1 (two proposers, **one problem-finder**) and
  [ADR 0063](../../../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)
  (`sre_ops` is an org-scoped slot, and is the `cloud_change` approver).
- Read the spec's **Review Notes 9 and 10** — Note 9 is the specific way this task goes wrong.
- Read, in the source: `agent_core/cli/infra.py::cmd_infra_propose` (`:210`) and
  `cmd_infra_audit` (`:340`); `agent_core/hosted_client.py::post_cloud_proposal` (`:164`);
  `agent_core/cloud_ops/proposal.py` (`ChangeProposal`, `kind="cloud_change"`);
  `agent_core/agents/{infrastructure,devops,sre}.py`; the three `claude_plugin/skills/{infrastructure,devops,sre}/SKILL.md`;
  `agent_monitoring/packet_types.py`'s `deployment_view` entry (`resources` required; `drift`,
  `pipeline_status` optional).
- **These are closed and are not forks.** The consumer is proposal **creation**, in the runtime, before
  `post_cloud_proposal` — **not** approval resolution and **not both** (VD11). **Infrastructure
  produces and gets no check. DevOps consumes and gets Step 0. SRE gets neither.**
- **No cloud mutation, at all.** ADR 0057 stands. The packet gates whether a proposal may be *opened*.
- The cloud path has **no dossier**. The `deployment_view` packet is subject-typed the way the cloud
  proposal path already identifies its work; do not invent a dossier for it, and do not route it through
  `tasks/01`'s whole-set mode. It uses the single-type `--packet-id --expected-type` door.
- Record `uv run pytest` before your first edit.

## Steps

1. **Infrastructure produces the `deployment_view`.** `cmd_infra_audit`'s read-only inventory and drift
   read is the source: after a successful read, write one `deployment_view` packet with
   `producer='agent'`, `produced_by='infrastructure'`, `status='draft'`, `payload_json` carrying
   `resources` (required) and `drift` / `pipeline_status` where the read produced them. A human with the
   `sre_ops` slot signs it through D10's existing sign route — **no new signing path**.
2. **Infrastructure gets no admission check** (VD11). It consumes no packet and proposes nothing.
3. **DevOps admits before proposing.** `cmd_infra_propose` — and any other call site that reaches
   `hosted_client.post_cloud_proposal` — gains a required `--packet-id` expecting `deployment_view`, and
   calls the existing `require_admitted_packet` **before** the post. Refusal ⇒ ADR 0101 §4's diagnostic,
   exit non-zero, **no proposal posted and no `cloud_change` approval created**.
4. **No hosted-side guard.** `_approve_cloud_change_gate` and `_require_cloud_change_approver` are not
   edited. One rule, one enforcement site (VD11).
5. **SRE is untouched.** No Step 0, no packet, no admission call. If this task edits
   `agent_core/agents/sre.py` or `claude_plugin/skills/sre/SKILL.md` for anything other than a
   clarifying sentence saying *why* it has no gate, re-read ADR 0061 §1 (Review Note 9).
6. **The plugin path.** `claude_plugin/skills/devops/SKILL.md` gains a Step 0 that shells to
   `agent-cli admit-packet --packet-id <id> --expected-type deployment_view` before any proposal step,
   relaying a non-zero exit verbatim and stopping.
   `claude_plugin/skills/infrastructure/SKILL.md` documents that its audit **produces** the packet and
   that it has no Step 0. `claude_plugin/skills/sre/SKILL.md` states it consumes and produces no packet,
   with the ADR 0061 reason. Bump `claude_plugin/.claude-plugin/plugin.json` `version`.
7. **Docs.** `map/05-surface-map.md` — `infra-propose`'s **BREAKING** `--packet-id`, `infra-audit`'s new
   production, and the §3 skills table for all three. `map/03-runtime-flows.md` — the cloud-ops flow
   gains the produce → sign → admit → propose sequence. `map/01-feature-map.md` if a feature row's file
   set changed. `docs/status/deployment.md` — a dated entry (this is the `deployment` stream's surface,
   even though the session's stream is `agent-context`; note the cross-reference rather than writing a
   second diary). `docs/status/plugin-packaging.md` — a dated entry.

## Evaluation Criteria

- **Infrastructure produces.** A stubbed `agent-cli infra-audit` run leaves exactly one
  `deployment_view` packet, `producer='agent'`, `produced_by='infrastructure'`, `status='draft'`,
  non-empty `resources`. Show the row.
- **DevOps refuses without one.** `agent-cli infra-propose …` with no `--packet-id` exits non-zero with
  the four-part diagnostic naming `deployment_view` and `sre_ops`; **no** HTTP POST is made (stub
  `post_cloud_proposal` to raise if called) and **no** `cloud_change` approval exists afterwards. Show
  the exit code and the empty approvals query.
- **DevOps proceeds with a signed one.** Sign the packet, re-run: exit 0, exactly one `cloud_change`
  approval created. Show both.
- **The six refusal modes hold on this caller**, including **unreachable**. Show all six exit codes.
- **SRE has no gate.** `grep -rn "admit-packet\|require_admitted_packet\|packet_id" agent_core/agents/sre.py claude_plugin/skills/sre/SKILL.md`
  → **no admission call** (a prose sentence explaining the absence is expected and allowed).
  **Review Note 9.**
- **Infrastructure has no gate.** The same grep over `agent_core/agents/infrastructure.py` and its
  `SKILL.md` shows production only, no admission call.
- **No hosted-side guard.** `git diff agent_monitoring/api/_helpers.py` shows no new refusal in
  `_approve_cloud_change_gate` or `_require_cloud_change_approver`.
- **No cloud mutation.** The existing read-only grep test over the cloud-ops modules passes unchanged;
  `git diff` introduces no write/create/delete SDK call. **Review Note 10.**
- **Still exactly one validation function.** `grep -rn "def require_admitted_packet" agent_core/` → **1**.
- **No skip/force/offline flag anywhere.** `grep -rniE "no.?packet.?check|skip.?packet|skip.?admission|force.?packet|packet.?bypass"`
  over `agent_core/ agent_monitoring/ claude_plugin/ cloud_deployment/` → no matches.
- **`claude plugin validate claude_plugin --strict`** → passes, exit 0.
- **`uv run pytest`** at or above the recorded baseline, exit 0. Report both counts.
