# 0175. The cloud-change revert is dropped — the `cloud_change` proposal gate stays

**Status:** Accepted
**Date:** 2026-09-20
**Stream:** `deployment`
**Closes:** the 2026-09-19 revert intent that lived only in `temp-backlog.md` item 1 (the file was
deleted 2026-09-20 in v0.6.13 with the item unresolved — it was never an ADR and never built).
Supersedes nothing.

## Context

Track C built the cloud read-and-propose path gated by a `cloud_change` approval owned by the
SRE/Ops slot ([ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md),
[ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md),
[ADR 0063](0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md); the
approval card built 2026-09-11). On 2026-09-19 the owner decided the cloud agents should become
view-only and the gate removed, and a backlog item was written with open questions Q1.1–Q1.5 (Mode A
never closed). The work was never scheduled or implemented. The backlog file was deleted on
2026-09-20 with the item still open, which left workflow doc 03 contradicting the
[HITL decision model](../product/hitl-decision-model.md) row 11 until the 2026-09-20 alignment run.

## Decision

The revert is **dropped**. The `cloud_change` gate, the proposal commands
(`pipeline-rerun-proposal`, `pipeline-author`, `infra-propose`, `infra-verify`), the
`ChangeProposal` artifact and the SPA card stay as built; ADRs 0057/0061/0063 stand unchanged. The
backlog item's open questions (Q1.1–Q1.5) are moot. Unaffected and unchanged: deployment *checking*
is view-only with no `cloud_change` approval ([ADR 0172](0172-baseline-section-07-is-a-cloud-read-human-confirmed-write-up-rendered-by-code-and-deployment-checking-is-view-only.md)
§4, carried by [ADR 0173](0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md))
— that rule was always narrower than the agent-level gate and remains in force.
