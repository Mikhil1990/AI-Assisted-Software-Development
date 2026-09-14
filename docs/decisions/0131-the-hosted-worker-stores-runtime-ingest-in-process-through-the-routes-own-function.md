# 0131. The hosted worker stores runtime ingest in-process, through the route's own function

**Status:** Accepted
**Date:** 2026-09-14
**Unit:** U2 entry, third code-lane candidate ([unit-catalog.md](../roadmap/unit-catalog.md) § U2) · stream `frontend-ux`
**Narrows:** [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) — report over HTTP with a PAT, fail open to a spool — for the one runtime that has no PAT by design.

## Context

Three onboarding outputs reached the database **only** over HTTP with `AGENT_PLATFORM_PAT`:
baseline sections (`POST /api/baseline/sections`), the documentation mirror
(`POST /api/docs-mirror/files`) and interview answers (`POST /api/profile/answers`). The hosted worker
runs `agent-cli` inside the App Service with direct DB access and, by design, no PAT. So on
2026-09-14 a hosted onboard (job `9cbb3b31`) ended `succeeded`, every step said `done`, and all three
tables held 0 rows; the output sat in `/root/.agent-platform/spool/` inside the container, where
nothing ever flushes it and a restart deletes it. Only `onboarding_state` already had a direct-DB
branch (`cmd_onboard_repo`'s `persist()`).

Two of the three routes do more than a store call: baseline ingest recomputes staleness on a version
bump (unit D3); answer ingest validates the field against the ontology, writes some answers through
to `org_runtime_config`, and opens `profile_ratification` gates. A worker that called only the store
functions would be a weaker copy of the route.

## Decision

1. **The route's logic lives in one module-level function in `agent_monitoring/api/_helpers.py`** —
   `ingest_baseline_section`, `ingest_doc_mirror_files`, `ingest_profile_answer` (plus
   `get_baseline_section_input_digest` for the input gate). The three routes call them and map
   `LookupError` → 404, `ValueError` → 422. Their HTTP contracts are unchanged.
2. **When `AGENT_PLATFORM_PAT` is absent and an `org_id` is known, `agent-cli` calls those functions
   in-process** (`cli/reporting.py::_post_or_spool_baseline` / `derive_and_report_baseline_section`,
   `cli/onboard.py`'s mirror and answer reporters). With a PAT, the HTTP + spool path is untouched.
   This is the same switch `persist()` already uses.
3. **The import is lazy, inside the no-PAT branch only**, so `agent-cli` stays importable without the
   `monitoring` extra — the sanction `dossier.py → _helpers.store_dossier_proposed_personas` already
   has in `map/02`.
4. **A direct write that fails raises (baseline, mirror) or is logged and counted (a single answer)**;
   it is never spooled, because on the hosted worker a spool is data loss.
5. **An onboarding step whose output was only spooled or not saved reports `error`, not `done`**
   (`agents/onboarding.py::_saved_step_outcome`), with the reason in the step's `error` text.

## Consequences

- New module edge: `agent_core/cli/{reporting,onboard}.py` → `agent_monitoring.api._helpers` (lazy).
- `cmd_open_dossier`'s sections 11/10 use the same shared reporter, so a hosted `open-dossier` job now
  stores them too.
- A customer runtime with **no** PAT but an `--org-id` now writes to its local monitoring DB instead
  of spooling — the same thing `persist()` already did for `onboarding_state`.
- Still spool-only, and not hosted jobs today: `report-run`, `infra-propose`, and
  `infra-audit --report-baseline` (no `org_id`; `tenant_id="local"`).
- Rejected: a new leaf module (`agent_monitoring/ingest.py`) raising plain exceptions — a cleaner edge,
  but the write-through validation and its constants would move with it for no behavioural gain.
- Rejected: giving the hosted worker a PAT. A long-lived platform token inside the job environment
  to call its own process over HTTP adds a credential without adding a boundary.
