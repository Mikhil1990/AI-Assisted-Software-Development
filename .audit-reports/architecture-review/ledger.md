# Ledger — architecture-review

| date | commit | area | reason | verdict | findings | report |
|---|---|---|---|---|---|---|
| 2026-09-16 | d000b86 | agent_core/pipeline.py | never reviewed | act | 1 | 2026-09-16-full |
| 2026-09-16 | d000b86 | agent_core/agents/ | never reviewed | ok | — | 2026-09-16-full |
| 2026-09-16 | d000b86 | agent_core/cli/ | never reviewed | ok | — | 2026-09-16-full |
| 2026-09-16 | d000b86 | agent_monitoring/db router | never reviewed | ok | surface:2(both checker false-positives) mirror:0 dupes:13 | 2026-09-16-full |
| 2026-09-16 | d000b86 | agent_monitoring/api/ approval path | never reviewed | watch | W1 | 2026-09-16-full |
| 2026-09-16 | d000b86 | agent_core/orchestrator.py | never reviewed | ok | — | 2026-09-16-full |
| 2026-09-16 | d000b86 | cloud_deployment/agent_serverless/adapters/ | never reviewed | ok | — | 2026-09-16-full |
| 2026-09-16 | d000b86 | claude_plugin/ | never reviewed | ok | — | 2026-09-16-full |
| 2026-09-30 | 63bb389 | phase-b/86 (U43+D19 split) | never reviewed | ok | 4 sessions, 0 migrations | 2026-09-30-phase-b-86-spec |
| 2026-09-30 | 63bb389 | agent_core/close_proposals.py (planned) | never reviewed | act | #1 layer-leak, fixed in spec same session | 2026-09-30-phase-b-86-spec |
| 2026-09-30 | 63bb389 | section sign-off resolve path (ADR 0237 §1) | never reviewed | ok | — | 2026-09-30-phase-b-86-spec |
| 2026-09-30 | 63bb389 | repo-docs write path | never reviewed | watch | full-write survival relies on one caller | 2026-09-30-phase-b-86-spec |
| 2026-10-01 | 63bb389 | agent_core/close_proposals.py | 2026-09-30 act | watch | #1 unbounded signed-record input | 2026-10-01-phase-b-86-session-c |
| 2026-10-01 | 63bb389 | agent_core/cli/close_update.py (brain half) | never reviewed | watch | #2 empty record reads as no change | 2026-10-01-phase-b-86-session-c |
| 2026-10-01 | 63bb389 | section sign-off resolve path (ADR 0237 §1) | 2026-09-30 ok | ok | — | 2026-10-01-phase-b-86-session-c |
| 2026-10-01 | 63bb389 | agent_monitoring/frontend/src/pages/Approvals.tsx (proposal card) | never reviewed | ok | — | 2026-10-01-phase-b-86-session-c |
| 2026-10-05 | 835bf8f | Analysis→Design hand-off (both sign routes) | never reviewed | ok | — | 2026-10-05-adr-0258-stalled-stage |
| 2026-10-05 | 835bf8f | POST /api/dossiers/{id}/restart-stage | never reviewed | watch | #1 check-then-insert race | 2026-10-05-adr-0258-stalled-stage |
| 2026-10-05 | 835bf8f | GET /api/dossiers/{id} stall (stalled_stage) | never reviewed | watch | job scan unbounded but gated | 2026-10-05-adr-0258-stalled-stage |
| 2026-10-05 | 835bf8f | POST /api/packets/{id}/sign | never reviewed | ok | — | 2026-10-05-adr-0258-stalled-stage |
