# 0012. The hosted webhook path gets a dashboard HITL gate, same as the local path

**Status:** Accepted — **built** (unit R11, spec phase-b/28, 2026-08-31), shaped by [0064](0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md): the gate governs the outward PR signal and never blocks merge
**Date:** 2026-08-22

## Context

[ADR 0001](0001-dashboard-first-hitl-with-pr-sync.md) made the dashboard the primary decision surface
for every persona, but only ever described the local path. Scenario E in
[06-runtime-view.md](../architecture/06-runtime-view.md) — the hosted webhook path
(`cloud_deployment/agent_serverless/`) — runs the same pipeline but posts a sticky PR comment and
records a run with **no human waiting in a dashboard**: it is analysis-and-report, not
analysis-and-gate. [11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md)
flagged this as unresolved: two flows with different human contracts existing under one architecture,
with ADR 0001 silent on which one wins for a hosted tenant.

## Decision

The hosted webhook path must gate on the same dashboard approval a local run does — a hosted tenant's
PR-triggered run is analysis-and-gate, not analysis-and-report. A hosted run pauses at the same
`approvals` control points ([approval-model.md](../product/approval-model.md)) as a local run before
anything consequential happens (patch apply, PR merge), rather than only commenting and moving on.

This is a scope decision, not a build: the gate itself is not implemented yet. It resolves *which
model wins* per ADR 0001's open question, so hosted-path work can be designed against it instead of
guessing.

## Consequences

- The hosted adapters (`cloud_deployment/agent_serverless/adapters/{azure,gcp,aws}_functions.py`) will
  need to create a pending `approvals` row and pause, the same way the local approve-then-resume flow
  works, instead of running the pipeline to completion synchronously inside the webhook request.
- No auth exists on the dashboard yet ([02-constraints.md](../architecture/02-constraints.md)) — this
  is a hard prerequisite before a hosted tenant's persona can act on a gate that isn't the operator
  running it on `127.0.0.1`. This ADR does not resolve that; it depends on it.
- Tracked as not-yet-built in [status/not-built.md](../status/not-built.md); this ADR records the
  target shape so that work is scoped correctly when it starts.
- Does not change Scenario A–D (local path) behavior.
