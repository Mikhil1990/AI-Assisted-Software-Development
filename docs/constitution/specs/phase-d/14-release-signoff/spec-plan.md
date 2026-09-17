# Spec Plan: Release Sign-off — §07 Deployment View and §11 Risks, accountable to SRE/Ops

**Unit:** D4 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d4--release-sign-off-07-deployment-view-11-risks). Independent of D5/D6/D7/A6.

**Status:** `built` · 2026-09-01 · unit D4 · tests 343 · stream `agent-context` · [ADR 0073](../../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md), [ADR 0074](../../../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md). `tasks/01` implemented and verified — see [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md), entry "phase-d/14 (unit D4), tasks/01".

---

## Start here

- Adds SRE/Ops sign‑off for Deployment View (§07) and Risks (§11) as `section_ratification` gates scoped to the org’s `sre_ops` persona.
- §07 baseline is posted via `agent-cli infra-audit --report-baseline` with a deterministic `input_digest` so unchanged cloud state does not cause version churn.
- §11 ratification gate attaches the latest reliability `audit_report` as evidence without altering the section text.
- Introduces nullable `repo_connection_id` on `audit_reports` and makes the `--report-baseline` flag opt‑in.
- Leverages existing ratification and staleness mechanisms; no new tables or enforcement logic added.

---

## Review Notes

- **§07 must never gain a `BaselineDeriver` prompt.** If a task adds `"07"` to `BASELINE_SECTIONS` or
  writes `agent_core/prompts/baseline/07/`, that is VD1 reversed — reject it.
- **The input-digest must be computed from `findings`, never from `narrative`.** If a task hashes the
  LLM narrative text (or omits the digest entirely), §07 will churn every re-run — VD2 violated,
  reject it.
- **The approver gate must be persona-keyed.** If a task branches on `arc42_section in ("07","11")`
  instead of `approval["persona"] == "sre_ops"`, it will silently fail to gate a future `sre_ops`
  section and will incorrectly gate a future non-`sre_ops` use of 07/11 — ADR 0074 violated, reject it.
- **§11's `text`/`version`/`content_hash` must not change because of the attach.** If a task's §11
  attach path calls `upsert_baseline_section` or otherwise touches the section row, that is ADR 0073
  reversed — reject it. The attach is a `patch_data` write on the *approval*, nothing else.
- **No joint release object.** If a task introduces an `approvals.type` other than the existing
  `section_ratification`, or any table/column that spans both 07 and 11 as one row, that is VD4
  rejected — reject it.
- **Other `section_ratification` personas must remain self-service.** The `403` test for `sre_ops`
  and the *absence* of a `403` for section 01 are both required criteria — a task that only tests the
  gated path has not proven the narrowing.
- **Nothing here enforces staleness.** If a task adds a check that blocks an action because §07/§11 is
  stale, that is ADR 0039 reversed — reject it; this spec only changes who may resolve a gate.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD1 | **§07's baseline text is `agent-cli infra-audit`'s existing narrative, posted directly via `report-baseline` — no second LLM pass, no new `BaselineDeriver` prompt. Adding `07` to `BASELINE_SECTIONS` and writing a new prompt pair was rejected: it would re-narrate the same read-only inventory a second time for no benefit, and the existing narrative is already arc42-§07-shaped (`## Summary / ## Inventory / ## Drift / ## Answer`). | User | 2026-09-01 |
| VD2 | **§07 must not churn on LLM phrasing.** Because the narrative is a fresh LLM call every `infra-audit` run, posting it as‑is with no gate would version‑bump §07 (and eventually stale a ratification) on wording differences alone when the cloud didn't change. `--report-baseline` computes `input_digest` from the deterministic `findings` dict (never the narrative) and passes it to `report-baseline`, reusing `upsert_baseline_section`'s existing digest‑match no‑op — the same trap ADR 0048 §2 solved for the five `BaselineDeriver` sections, applied by hand here since §07 bypasses that module. | User (grounded in `baseline_deriver.py` / `upsert_baseline_section` read during this session) | 2026-09-01 |
| VD6 | **`audit_reports` gains `repo_connection_id` (nullable, additive) in this unit, not deferred.** `get_latest_audit_report` is tenant‑scoped only today; for a multi‑repo org this makes D4's §11 attach non‑deterministic about which repo's digest it shows. Deferring it was considered and rejected: D4 is the first caller for which the gap is a real, demonstrable wrong‑answer, not a hypothetical one, and the fix is a one‑column additive migration plus threading an already‑available value through three existing call sites — small enough to close now rather than open a second unit to close it later. | User (raised as a gap found while reading `db_sqlite.py::get_latest_audit_report` during this session) | 2026-09-01 |
| VD7 | **`--report-baseline` on `agent-cli infra-audit` is opt‑in, not the default.** Matches `agent-cli report-run`'s sibling pattern (ADR 0044) of explicit, separate reporting rather than folding a new side effect into an existing command's default behavior; also avoids every plain `infra-audit` call (including CI/local ones with no `AGENT_PLATFORM_PAT`) silently starting to spool baseline records. | User | 2026-09-01 |

## Success Criteria

- [ ] `uv run alembic upgrade head` adds `audit_reports.repo_connection_id`; `downgrade -1` drops it cleanly (SQLite live; Postgres dialect-neutral).
- [ ] `agent-cli infra-audit --cloud azure --report-baseline` (with credentials + a repo connection configured) creates a `baseline_sections` row for `arc42_section="07"`, `status="observed"`, `version=1`.
- [ ] Running it again with an unchanged live inventory does **not** bump §07's version (input-digest no-op), even though the narrative text differs across the two LLM calls.
- [ ] Running it with a changed inventory bumps §07's version to 2.
- [ ] `POST /api/baseline/sections/{07-id}/ratification {persona: "sre_ops"}` opens a gate with `assigned_to` populated from `org_personas["sre_ops"]` when set, else the org's earliest admin (substitute).
- [ ] `POST /api/approvals/{id}/approve` for that gate: succeeds when called by the resolved assignee or an org admin; returns `403` (`DossierGateForbidden`) for any other org member.
- [ ] The same open/approve/reject behavior holds for a `section_ratification` gate on section 01 (or any non-`sre_ops` persona) **unchanged** — self-service, no `403` for an unrelated member.
- [ ] Opening a ratification on section 11 attaches the latest `audit_reports(kind="reliability")` row for that repo connection into `patch_data["audit_report_id"]`; approving it does not change section 11's `text`, `content_hash`, or `version`.
- [ ] With two repo connections in one org, each with its own `kind="reliability"` report, opening a §11 ratification for repo A attaches repo A's report, not repo B's.
- [ ] A later amendment to §07 or §11 (any version bump) stales the resolved `sre_ops` ratification and opens a fresh gate — via D3's **existing, unmodified** `recompute_section_staleness`, with no new code path.
- [ ] `uv run pytest` → baseline + new tests, no regressions. Real number in the log.
- [ ] `map/04`, `map/05` updated; implementation-log + agent-context entries dated.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
