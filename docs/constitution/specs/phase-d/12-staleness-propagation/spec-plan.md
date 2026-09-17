# Spec Plan: Staleness Propagation — a ratification goes stale when its section moves

**Unit:** D3 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d3--staleness-propagation). **Last link of the D1 + D2 → D3 chain — the headline of the whole document layer.**

**Status:** `built` · 2026-08-30 · unit D3 · tests `272` · Mode A + Mode B (`tasks/01`, Steps 1–8) both closed. Migration `0025`; the signed section text is snapshotted onto the ratification record, a deterministic `recompute_section_staleness` flags stale ratifications on a real version bump and opens a fresh gate per persona, `GET /api/approvals/{id}/delta` renders the prose diff + current artifacts, minimal SPA markers. Nothing enforces (ADR 0039). Postgres unverified in-room. **The D1 + D2 → D3 chain is now closed.**

---

## Start here

When a baseline section’s `version` advances past the `ratified_against_version` of a signed ratification, that ratification is marked **stale** and a fresh `section_ratification` gate is opened for the original signer. The stale record shows a **delta** – a unified prose diff plus current correspondence artifacts – and remains in the persona’s queue until re‑ratified. This propagation surfaces, but does not enforce, staleness, fulfilling the product‑vision core capability of surfacing what a sign‑off was signed against and whether it still holds.

---

## Review Notes

- **The trigger is `version`, full stop.** If a task makes staleness fire from a `section_correspondence_edges`
  change, a git push, or a timer, that is VD1 / VD8 violated — reject it.
- **`stale` is monotonic.** Grep for any write of `stale = 0` outside the migration default. There
  should be none. A re-ratification does not clear the old row — it adds a new one (ADR 0035).
- **The original approval is never reopened.** If a task flips the staled row back to `pending`
  instead of opening a fresh gate, that is VD4 rejected and edges into ADR 0039's "quietly clearing".
- **No enforcement.** If any endpoint gains a "stale → 409/403" branch, that is ADR 0039 rejected —
  this unit surfaces, it does not block.
- **The delta is a diff, not a dump.** If `/delta` returns the whole current section text instead of
  a `difflib` diff, that is VD2 / product-vision §6.1 ("delta review, not a full re-read").
- **Best-effort recompute.** A `recompute_section_staleness` exception must not 500 the ingest — the
  section must still store. Wrap it; log at `error`.
- **Idempotency is not optional.** The recompute runs on every version-bumping ingest; it must not
  stack fresh gates. The "twice" criterion is the check.
- **No LLM.** `recompute_section_staleness` and `/delta` import no model client (VD7).
- **This is the last link — don't scope-creep into D4/D5.** No release sign-off object, no whole-
  baseline snapshot, no greenfield vision section.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD1 | **Propagation = the direct trigger + D2 edges for the delta.** The stale trigger is deterministic: a ratified section's `version` moving past `ratified_against_version`. Because the input document (ADR 0048 §2) already contains codebase‑map artifacts, a code change that matters re‑derives the section anyway. D2's `section_correspondence_edges` are used to render "which code this section covers" in the delta and to power the reverse query — not as an independent trigger. A separate code‑push trigger and a "suspect but not stale" third state were rejected. | User | 2026-08-30 |
| VD2 | **The delta shown to the signer = a prose diff + the section's current correspondence artifacts.** Prose diff of the signed snapshot vs the current section text (`difflib`), plus `get_section_artifacts`. "Version numbers + full current text" was rejected (that is the full re‑read product‑vision §6.1 rules out); "prose diff only" was rejected (drops the code‑footprint context D2 exists to give). | User | 2026-08-30 |
| VD3 | **The ratified text is snapshotted onto the ratification record at ratify time.** `baseline_sections` overwrites `text` in place on a version bump — there is no history. Rather than a full per‑version history table, the `approvals` row for a `section_ratification` gate carries `section_text_snapshot` + `section_snapshot_version`. ADR 0047 §2 already defers a whole‑baseline snapshot to unit D4; a full history table can be promoted there if a release needs it. | User | 2026-08-30 |
| VD4 | **A stale ratification flags the resolved row and opens a fresh gate — it does not reopen the original.** The resolved `approvals` row is the persona's historical record (ADR 0035) and gains `stale` + `stale_against_version`. A **new** `section_ratification` gate is opened against the current version, `persona`/`assigned_to` copied, `supersedes` = the staled approval. Reopening the original to `pending` was rejected — it destroys the record and edges toward "quietly clearing" (ADR 0039). "Flag only, no fresh gate" was rejected — it gives the signer no queued action. | User | 2026-08-30 |
| VD5 | **Minimal read‑only SPA marker.** A stale badge in `BaselinePanel` and a stale marker + delta link in `Approvals.tsx`. A dedicated staleness queue screen was rejected as overlapping unit S2's per‑person queue and exceeding the done‑condition. API + store only was rejected — "a stale flag nobody can see isn't *surfaced*" (ADR 0039). | User | 2026-08-30 |

## Success Criteria

- [ ] `uv run alembic upgrade head` adds the 4 `approvals` columns; `downgrade -1` drops them cleanly (SQLite live; Postgres dialect-neutral).
- [ ] Ratifying a `section_ratification` gate at section version N → the approval row has `section_text_snapshot` = the section text and `section_snapshot_version = N`.
- [ ] Ingesting a **text-changing** re-derivation of that section (version N→N+1) → the resolved approval now has `stale = 1`, `stale_against_version = N+1`; **and** exactly one new `section_ratification` gate exists, `status = pending`, `persona` + `assigned_to` matching the staled row, `supersedes` = the staled approval id.
- [ ] Ingesting a **no-op** re-derivation (matching `input_digest`, or identical text) → `stale` stays `0`, **no** new gate. (This is the churn check.)
- [ ] Ingesting the same version-bumping derivation **twice** → still exactly one fresh gate (idempotent recompute).
- [ ] A section with **two** persona ratifications, both older than the current version → both flagged, two fresh gates, one per persona.
- [ ] `GET /api/approvals/{fresh_gate_id}/delta` → `signed_version` = N, `current_version` = N+1, `prose_diff` is a non-empty unified diff, `current_artifacts` is a list (possibly empty for 11/10).
- [ ] `GET /api/approvals?assigned_to=me&stale=true` returns the flagged resolved row; `&stale=false` / omitted does not (unless it's also pending).
- [ ] Re-ratifying the fresh gate at N+1 → new snapshot at N+1; the **old** stale row is unchanged (still `stale=1`) — nothing auto-cleared it.
- [ ] No endpoint anywhere rejects an action "because a section is stale" (grep the diff — there is no such branch).
- [ ] `BaselinePanel` renders the stale badge; `Approvals.tsx` renders the marker + delta link; `tsc --noEmit` clean.
- [ ] `uv run pytest` → baseline + new tests, no regressions. Real number in the log.
- [ ] `map/04` (`approvals` columns), `map/05` (`/delta`, `?stale=`) updated; implementation-log + agent-context entries dated.

## Governing ADRs

- [0041-phases-are-replaced-by-a-flat-catalog-of-independent-units](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)
- [0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
- [0035-only-human-decisions-ratify-each-persona-has-a-decision-queue](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
- [0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
