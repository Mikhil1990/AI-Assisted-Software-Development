# Spec Plan: A request carries a short kind-prefixed heading, and Sessions becomes the live view of every request in flight

**Status:** `built` · 2026-09-21 · unit G12 · tests 689 · stream `frontend-ux` · migration `0062_dossier_title` + intake fallback heading, `open-dossier` fail-open LLM heading pass, `request` join on `GET /api/sessions`, Sessions re-faced as the live view; verified in a real browser as requester/member/PM/admin-requester; **not verified:** Postgres mirror (no live Postgres), a PR-linked request run · governing ADR [0183](../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Depends on:** the product-scoped intake built by phase-b/49 (`POST /api/orgs/{org_id}/dossiers`), the
in-request level-1 open and the job's persona-refresh helper built by phase-b/54 ([ADR 0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)),
the 1:1 session↔dossier binding ([ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md),
migration 0019's `sessions.dossier_id`) and the fail-open persona pass — all built.
**Governing ADR:** [0183](../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md),
[0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md),
[0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md),
[0122](../../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md),
[0176](../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md),
[0181](../../../../decisions/0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md),
[0182](../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md).

## Start here

| Session | Task file | Depends on |
|---|---|---|
| One session, two grouped tasks (CLAUDE.md §2: **one migration max — `0062` here**; `tasks/01`'s Evaluation Criteria verified in full before `tasks/02` starts) | [`01`](tasks/01-dossier-title-migration-fallback-heading-and-job-generation.md) — the migration, the fallback heading at intake, the job's fail-open LLM pass, the read-shape change | none |
| | [`02`](tasks/02-spa-headings-and-the-live-sessions-view.md) — the heading on the request page and every card; the Sessions list re-faced as the live view; docs reconcile; closes the spec | `01` |

## Problem

A request is stored as its own text, but nobody can find or recognise it again: the Sessions list
names requests `Dossier <8 uuid chars>` or a raw PR URL, no surface links to the request page, and
the Inbox card shows none of what is being signed. The product owner decided every request gets a
short, system-written, kind-prefixed heading so every surface can name a request in words a person
recognises. Full evidence and the decisions: [ADR 0183](../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md).

## Existing System Fit

Everything reused, nothing new: the intake route and its synchronous dossier/session/job creation
(`api_open_dossier`, `_app.py:4365–4377`), the `open-dossier` job's clone-free default path and its
fail-open persona pass (`cmd_open_dossier`, `_compute_and_store_required_personas` — the heading pass
is the same shape: best-effort, recorded when it fails), the shared `WORK_KINDS` label list
(`RaiseRequestModal.tsx:26–38`), `finish_run_record`'s report, and the session list/detail routes
(`_app.py:3535–3574`, `SELECT *` rows that already carry `dossier_id`). One new narrow store write
(set a still-open dossier's `title`) through the `db.py` seam, both backends.

## Functional Behavior

Submitting a request stores the **fallback heading** — `<Kind>: <first ~8 words of request_text>` —
synchronously at intake, so the request appears named in every list instantly. The `open-dossier`
job, after its persona pass, asks the LLM for a few words and replaces the fallback on the still-open
dossier; the LLM never writes the prefix, the kind always wins, a PR never overrides it. A heading
failure is recorded (named note on the run report and the stored payload) and never blocks or delays
anything; the fallback stands. Requests created before this change keep the fallback heading
permanently — no backfill. The Sessions list renders each request's heading, kind, stage, a
"waiting on \<who\>" line and its age, newest first, with a "waiting on me" filter, and every row
opens the request page. The heading is system-written only — no editing, no regenerate.

## Data Changes

Migration `0062_dossier_title` (the session's one migration): `dossiers.title` Text, nullable, both
backends, `batch_alter_table` as in `0061`. Nullable because legacy dossiers are never backfilled —
renderers derive their fallback from `work_kind` + `request_text` when `title` is null.

## Decisions Required

None. All rows were asked and closed on 2026-09-21, recorded in
[ADR 0183](../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md):

| # | Decision | Status |
|---|---|---|
| D1 | Kind prefixes: the exact word per kind, and whether PR overrides | ~~**Closed 2026-09-21** — ADR 0183 §1: the kind always wins ("in request we select label that always wins"); prefixes are the `WORK_KINDS` labels — Feature, Enhancement, Bug, Incident, Security, Tech debt, Hotfix, Compliance, Other; no "PR:" prefix; a kind correction at level-1 re-derives the prefix. → VD1~~ |
| D2 | Heading length, who writes it, can a person edit or regenerate | ~~**Closed 2026-09-21** — ADR 0183 §2/§3: a few words, target ≤ 8 words / 60 characters after the prefix, LLM output trimmed to the bound; system-written only, no editing, no regenerate; follows the request text's language. → VD2~~ |
| D3 | Where the heading is generated and what happens on failure | ~~**Closed 2026-09-21** — ADR 0183 §2/§3: the `open-dossier` job (never the API route, ADR 0015), clone-free (ADR 0176 §2), worker-side config per ADR 0176 VD6; fail-open, recorded, never blocking; the fallback stands. → VD3, VD4~~ |
| D4 | What the fallback heading is, and do legacy requests get an LLM heading | ~~**Closed 2026-09-21** — ADR 0183 §2/§4: fallback = `<Kind>: <first ~8 words of request_text>`, stored at intake; legacy requests keep the fallback permanently — no backfill, no fix-up script (ADR 0182's shape). → VD5~~ |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | The heading is `<Kind>: <few words>`. `<Kind>` is the stored `work_kind` rendered through the one shared `WORK_KINDS` list; the prefix is a deterministic string the LLM never writes. The kind always wins; a PR link never appears in the heading. A level-1 kind correction re-derives the prefix from stored data — never a stored duplicate. |
| **VD2** | The LLM's few words are bounded: target ≤ 8 words / 60 characters after the prefix, trimmed before storage (ADR 0122's budget discipline). No person edits or regenerates a heading; there is no edit control anywhere. |
| **VD3** | Generation runs in the `open-dossier` job, after the persona pass, on the clone-free default path (ADR 0176 §2), with worker-side config resolution (`load_config(Path.cwd(), agent=<key>)`, ADR 0176 VD6 pattern). The API route never calls a model (ADR 0015). The pass never touches a closed dossier. |
| **VD4** | Failure is fail-open and surfaced (ADR 0100 §3, ADR 0039, ADR 0182 §3's shape): the dossier keeps its fallback, the failure lands as a named note in the run report and the stored payload ("heading failed: \<reason\> — fallback shown"), and submission, the gate and every list are unaffected. A reader can tell "the pass failed" from "not asked for". |
| **VD5** | The fallback heading — `<Kind>: <first ~8 words of request_text>` — is stored at intake in the same request that creates the dossier (one synchronous string join, no model). Legacy dossiers (title null) render the same fallback computed from stored data, permanently; no backfill, no migration beyond `0062`. |
| **VD6** | The Sessions list is the live view: each row shows the request's heading, kind label, stage (the stage strip's five stages), a "waiting on \<who\>" line computed from the same data `yourTurn()` uses, and age — newest first, with a "waiting on me" filter; every row links to `/orgs/:orgId/dossiers/:dossierId`. The `sessions` row stays the ADR 0049 container; `GET /api/sessions` gains the joined request fields; stuck requests stay visible; the digest-preview list view and the repo/actor filters are replaced (the digest moves to Features/the request page per [ADR 0184](../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md)). |

## Review Notes

The regressions a naive reading of the success criteria would let through:

1. **A legacy request must never render blank.** `dossiers.title` is null for every request created
   before `0062`. A check that renders only `title` shows an empty heading across the entire
   history. Every renderer falls back to the derived string from `work_kind` + `request_text`.
2. **A heading failure must not block, delay or blank anything.** A check that asserts the LLM
   heading exists after `open-dossier` runs **without credentials** will fail — and should: the
   fallback stands, the failure note appears, and the run still ends `succeeded`. Test with and
   without LLM credentials (phase-b/54's lesson).
3. **The prefix is not the LLM's word.** A model returning "Feature: fix the thing" must not yield
   "Feature: Feature: fix the thing" — the pass prompts for the few words only, and the stored
   value is trimmed/normalised.
4. **The kind correction re-derives, never duplicates.** A request whose kind is corrected at
   level-1 must not keep a stale stored prefix — assert the rendered prefix follows the corrected
   `work_kind` (derived at read or re-stamped on the narrow write, one mechanism, one place).
5. **The sessions join must not leak across orgs.** The live view joins `sessions` → `dossiers` →
   approvals; every read filters `org_id` (≡ `tenant_id`, ADR 0067) end to end — a member of org A
   sees none of org B's requests in any state.
6. **A finished job is not a finished request.** The Sessions row for a dossier whose `open-dossier`
   run succeeded still says what a human is waiting on ("Waiting on the product manager…"), never
   "done" — the phase-b/54 lesson in its new home.
7. **The "waiting on me" filter is data, not a rendering branch** (ADR 0163 §4): the same list for
   every member, filtered by the viewer's own assignments.
8. **One migration, both backends.** `0062` runs on SQLite and Postgres through the one
   `batch_alter_table` path; the Postgres run is verified or named as not verified, per the phase-b/54
   precedent.

## Constitutional Alignment

No code in this session (N17 — Mode A). The spec keeps the seams: storage through `db.py` (both
backends), the model behind `LLMClient`/`load_config`, the LLM call in the runtime job (ADR 0015),
fail-open surfacing (ADR 0039), one shell for every member (ADR 0018/0037), and the heading as a
narrow additive column — the simplest change that closes the gap (ADR 0031's unit-of-change
posture).
