# Spec Plan: Incidents versus known noise — the incident log and the show rule

**Status:** `built` · 2026-09-20 · unit U8 · tasks/01 built 2026-09-19, tasks/02 built 2026-09-20; one migration (`0060`) · not verified: a browser pass over the three screens, Postgres, a real LLM draft, the §11 signature observed going stale (per the 2026-09-20 phase-b log entry)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U8 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context`
**Depends on:** `agent-cli logdigest` (`agent_core/cli/logdigest.py`, unit A12, spec phase-3/10, ADR
0126), the observability adapters (`agent_core/integrations/observability/`, unit A6, ADR 0068/0072),
Incident Learning (`agent_core/agents/incident_learning.py`, ADR 0125), the SRE digest
(`agent_core/sre_digest.py`), baseline §11 and its input digest (ADR 0092/0136), and the §07
deployment write-up's log-capture capture (ADR 0173).
**Governing ADR:** [0174](../../../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md),
[0072](../../../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md),
[0126](../../../../decisions/0126-the-log-digest-window-query-may-fall-back-to-the-local-az-cli-sign-in.md),
[0136](../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md),
[0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md),
[0163](../../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md),
[0173](../../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md).

---

## Why this spec exists

Most warnings and errors in a product's logs are **already known and not corrected** — they are not
incidents. Nothing remembers them, so every `logdigest` run re-shows every chronic error, the
"Record incident" form would offer noise, and a wrong incident cited by Incident Learning contaminates
every future diff on those files. Separately, a product with **no telemetry integration** still logs —
to the cloud platform's central store — and only App Insights has a window read today. This spec
builds: a per-product **signature store** with a show rule (never-seen only, one exception), a
per-product **log profile** (LLM-drafted watch terms + parser overrides, human-confirmed), raw-log
window reads for all three clouds, the **two-table incident/signal store** (one migration), and the
readers that must all agree: the digest, the record-incident form, Incident Learning's wording, §11's
opt-in echo, and the Activity surfaces.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| 1 | ~~Incident vs known vs noise; what qualifies a candidate~~ | closed — ADR 0174 §1 (user: **never-seen only**, one exception) |
| 2 | ~~The signature: exact match or normalisation; what is not matched~~ | closed — ADR 0174 §2 |
| 3 | ~~States, transitions, who moves them; snooze/acknowledge~~ | closed — ADR 0174 §3, §4 |
| 4 | ~~Trend/rate re-surface triggers~~ | closed — ADR 0174 §3 Rejected (user: unnecessary compute waste; verified never implemented) |
| 5 | ~~Per-product watch terms: home, who drafts, who confirms~~ | closed — ADR 0174 §5 (user: separate per-product log profile, LLM-drafted) |
| 6 | ~~Parser: generic vs per-product~~ | closed — ADR 0174 §6 (user: auto-detect + profile overrides) |
| 7 | ~~Raw log sources for v1; where they run; raw VMs~~ | closed — ADR 0174 §7 (user: all three clouds, own sign-in, ignore raw VM) |
| 8 | ~~What a known signal looks like in the digest~~ | closed — ADR 0174 §8 (user: collapsed count line) |
| 9 | ~~Known issues vs baseline §11~~ | closed — ADR 0174 §9 (user: separate store + opt-in echo) |
| 10 | ~~Static/code warnings in v1~~ | closed — ADR 0174 Rejected (user: runtime logs only) |
| 11 | ~~The tables; one migration; the loader~~ | closed — ADR 0174 §10 (user: two tables, one migration) |
| 12 | ~~Who may mark `known`; scope of the mark; per product?~~ | closed — ADR 0174 §4 (user: any tech persona + admin; everything per product) |
| 13 | ~~Sizing and session split~~ | closed — VD13 (user: two grouped sessions) |

**No open rows.**

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **Classification is per product, per run, deterministic.** One lookup per signature: state `known` → quieted noise; never shown before → **new** (candidate); state `fixed` and seen again → **returned** (candidate). Nothing else is a candidate; no rate is ever compared across runs. |
| **VD2** | **Signature = (masked message template, service/logger, exception type, top stack frame).** Masking replaces numbers, GUIDs, quoted strings, file paths and timestamps with placeholders; ids, timestamps, paths, counts and emails are never matched. Exact match on the resulting signature — no fuzzy similarity, no LLM in the classify path (ADR 0006). New module beside `logdigest` (e.g. `agent_core/logs/signature.py`); both the file parser and every window query feed it. |
| **VD3** | **`signal_records` is the only cross-run memory.** One row per (product/connection, signature): masked template, service, exception type, top frame, state (`shown｜known｜fixed`), first_seen, last_seen, last_shown_at, marked_by, fixed_reference. The digest run **upserts** shown/last-seen and reads known/returned states — the run itself stays one-shot and stateless (ADR 0068 VD1); the memory lives in the table. |
| **VD4** | **`incident_records` is never machine-written.** Exactly the decided table shape: tenant-scoped plain log, frontmatter-shaped body, written only by a person pressing "Record incident". The form is prefilled from the dossier and, when the caller wants it, from the digest's candidate list (VD8) — the human confirms rather than types. |
| **VD5** | **Who marks `known`:** any org member holding a technical persona slot (Tech Lead, SRE/Ops, DevOps, Infrastructure) or an org admin; the mark is org-wide per product. The mark-`known` action carries an opt-in checkbox — "also record this as a risk in §11" — which appends a line to §11 through the normal authored path and nothing else (ADR 0174 §9). A PAT/token never marks (ADR 0151). |
| **VD6** | **The per-product log profile lives in `wiki_pages`** (`scope="log-profile"`, product-keyed, `origin="authored"` once confirmed; hidden from `GET /api/wiki` exactly as phase-b/46 VD10 hides `scope="audit"`). Content: watch terms (pattern + one-line why) and parser overrides (optional line-start regex, extra JSON keys, severity remapping). **Drafting:** one bounded, low-effort LLM pass over the product brain + §07's stored log-capture findings + the code map's service names, run on demand from the product's settings surface; every draft requires a person's confirm/edit before it takes effect (ADR 0006, 0035). An absent profile changes nothing — the generic parser runs. |
| **VD7** | **New one-shot window reads, per provider, own sign-in.** AWS CloudWatch Logs (`filter_log_events` over the window, the A6 module's own read call), GCP Cloud Logging, Azure Log Analytics tables (no App Insights SDK required) — each behind the existing `query_observability` family dispatch, reusing ADR 0126's degrade-with-a-named-note pattern (auth missing → note in "Read this first", exit 0, file half still useful). Ambient developer sign-in per provider (`az login` / `aws` / `gcloud`); hosted reads and raw-VM agent setup are out of scope. No poller, no schedule row (ADR 0068). |
| **VD8** | **Digest output.** `.md`: a "New or returned after fix" section on top listing candidates; known signals render as **one collapsed count line** ("N events across M known signals (quieted) — detail in the JSONL"); the JSONL keeps every record including known ones. `--all` behaviour and unknown-line preservation (VD6 of phase-3/10) are unchanged. |
| **VD9** | **Incident Learning wording.** A diff touching a file with a `known` (unfixed) signal says "known unfixed error here (marked by X, date)"; a diff touching a file with a past incident keeps today's past-incident wording. Both come from the one loader (VD10) — never a second copy of the store logic. |
| **VD10** | **One loader** (e.g. `agent_core/logs/store.py::load_signals` / `load_incidents`) serves every reader: `logdigest`, the record-incident form's route, Incident Learning, the SRE digest. Mirror incidents and app incidents dedupe by the item-4 rule (title+date). |
| **VD11** | **One migration, two tables, both backends** — migration `0060`: `incident_records` (the decided columns per VD4) + `signal_records` (VD3), tenant-scoped (`org_id ≡ tenant_id`, ADR 0067), product/connection-scoped rows, SQLite and Postgres through `agent_monitoring/db.py` store functions only. |
| **VD12** | **v1 boundary:** runtime logs only (files + the four window sources). No static/code warnings, no trend detection, no snooze state, no hosted raw-log reads, no raw-VM agent installation, no A2 route. §11's inputs are unchanged; the profile is not an automatic §11 input. |
| **VD13** | **Two grouped sessions, `tasks/01` → `tasks/02`.** Session 1 = migration + signature + store + loader + all `logdigest` changes (task 01). Session 2 = mark-`known` route + Record-incident form + profile drafting/confirm + Incident Learning wording + §11 echo + Activity surfaces (task 02). Each task's Evaluation Criteria are verified in full before the next starts (one migration total, so the one-migration rule holds). |
| **VD14** | **Who marks (session B, 2026-09-19, user):** Tech Lead + SRE/Ops persona slots + org admin. DevOps and Infrastructure are not assignable persona slots today, so ADR 0174 §4's four names narrow to the two that exist; adding the other two slots is a separate change. |
| **VD15** | **A drafted log profile is returned to the browser and stored only on Confirm** (session B, user) — no draft row, so dismiss trivially writes 0 rows. |
| **VD16** | **"What was found" gets one read route** `GET /api/products/{id}/found` (candidates + recorded incidents, never known), shown as a block on Home and Activity (session B, user). Agents reach the loader through `AGENT_PRODUCT_ID` / `AGENT_ORG_ID` (`store.load_agent_view`); unset → folder read unchanged. |

## Out of scope — stop and say so if a diff reaches these

- Static/code warnings (lint, deprecations, TODO markers) — own future unit, own ADR (ADR 0174 Rejected).
- Trend/rate comparison across runs, snooze states, per-person marks.
- Hosted raw-log reads (federated R12 path) and cloud-agent installation for raw VMs.
- The A2 inbound alert route; any poller, timer, schedule row or auto-created work request (ADR 0068).
- Re-opening "table, human-written" for `incident_records` (decided 2026-09-19).
- Changes to §11's input digest or to the doc mirror's verbatim rule.

## Review Notes — the regressions a naive reading passes

1. **Never-seen-only must not grow rate math back.** No cross-run count comparison anywhere; the
   returned-signal rule is a state lookup (`fixed` + seen), not a delta. A `known` spike stays quiet.
2. **`shown` bookkeeping is a fact, not a decision.** The upsert writes last_shown_at/state=`shown`
   and never a human state; `known`/`fixed` move only through the marking route with a session.
3. **The first-run flood must decay by run 2.** Run 1 on a noisy product records everything shown;
   run 2 must offer nothing as new unless genuinely unseen. Verify with two consecutive runs, not one.
4. **Known signals leave the `.md`, never the JSONL.** The collapsed count line is a display rule; a
   reader of the JSONL still finds every known record.
5. **Masking happens before hashing/matching.** A fixture whose only change is an order id/GUID must
   classify as the same signature; a changed exception type or template must not.
6. **`incident_records` gains no rows from a digest run** — only from the form's POST, with a session.
7. **Provider window queries degrade with a named note** (auth missing, SDK missing, network) — exit
   0, note in "Read this first", file half intact; never a silent empty digest (ADR 0126 pattern).
8. **The profile row is invisible to the wiki API** (`scope="log-profile"` filtered from
   `GET /api/wiki`) and absent-profile behaviour is the generic parser, unchanged.
9. **Both DB backends** — store functions in `monitoring_db` only; no backend-specific SQL.
10. **No tests added** (K7) — verification via the existing suite plus named commands in the task files.
11. **No poller.** No schedule row, no timer, no webhook; every write is a run the human pressed or
    the marking route a person called (ADR 0068).

## Start here

**One grouped session at a time: `tasks/01` → `tasks/02`** (the spec names the group; the one
migration is in tasks/01, so the one-migration-per-session rule holds).

| Session | Task | Stream | Delivers |
|---|---|---|---|
| 1 | [tasks/01](tasks/01-signal-store-signatures-and-logdigest.md) | `agent-context` | migration 0060 (both tables) + signature masking + store/loader + all `logdigest` changes (classify, quiet, candidates, collapsed line, three new window sources, profile overrides) |
| 2 | [tasks/02](tasks/02-marking-form-profile-and-readers.md) | `agent-context` | mark-`known` route + Record-incident form (candidates only) + log-profile drafting/confirm + Incident Learning wording + §11 echo + Activity/Home surfaces |
