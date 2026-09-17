# Spec Plan: Live log digest for agent sessions

**Unit:** A12 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-13 · pytest 669 passed, 12 skipped · unit A12 · stream `deployment`.

---

## Start here

- `agent-cli logdigest` reads live application logs and Azure Application Insights, normalizing them into a single JSONL file.
- Provides a one‑shot, read‑only digest for coding agents during live tests.
- Solves the problem of having separate log formats (local files vs App Insights) that must be joined manually.
- Reuses existing observability adapter (`azure_monitor.py`) and core query dispatch.
- No daemon, watcher, or additional cloud client is introduced; output is a plain file.

---

## Review Notes



## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D4 | Output shape? | ~~One JSONL file, one flat record schema, timestamp-sorted across both sources; optional `--md` human summary~~ (VD3) |
| D5 | Output location? | ~~`--out` path, default `./logdigest-<UTCtimestamp>.jsonl` in cwd — a plain file an agent session reads~~ (VD3) |
| D7 | New tests? | ~~No (K7) — fixture + real command runs are the signals; the file parser is still a pure module-level function so tests can be added later~~ (VD5) |
| D8 | Which sources in v1? | ~~Local log file(s) + Azure App Insights only. CloudWatch/GCP/Supabase windows are future work; the parser is provider-agnostic by design~~ (VD2) |

## Success Criteria



## Governing ADRs

- [0041-phases-are-replaced-by-a-flat-catalog-of-independent-units](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)
- [0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
