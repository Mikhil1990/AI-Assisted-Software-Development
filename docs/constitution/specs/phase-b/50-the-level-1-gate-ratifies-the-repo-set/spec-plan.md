# Spec Plan: The level-1 gate ratifies the repo set — sibling level-2 runs share one dossier-scoped answer set; a dropped hand-off is withdrawn

**Status:** `built` · 2026-09-20 · unit G8 · no migration; tasks/01–03 in two sessions (A backend, B SPA + docs) — governing ADR [0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) (gap G8), store seam [ADR 0178](../../../../decisions/0178-a-withdrawn-packet-records-why-and-no-longer-blocks-a-re-cut-hand-off.md) · pytest 691 passed · not verified: no real-browser pass over a live multi-repo org (SPA states shown against mocked `/api`), no Postgres run, the VD4 re-add path, the reject-path sibling resolution and the `/decision` route's `ratified_repos` thread-through were not demonstrated; no new tests (K7)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** gap **G8** — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps still open* · **Stream:** `agent-context`
**Depends on:** the level-1 approval fan-out (`_helpers.py::_approve_level_1_decision:3800`), the level-2 admission boundary (`agent_core/packet_admission.py::require_admitted_packet`), the planning-question gate machinery (`plan_submissions.py::_open_planning_question_gates`, `_helpers.py::_approve_planning_question:4153`, `_maybe_resume_planning:4198`), and the withdraw/cancel primitives (`db_sqlite.py::withdraw_packet:4243`, `cancel_job:1221`) — all built.
**Governing ADR:** [0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md),
[0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md),
[0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md),
[0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md),
[0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md),
[0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md).

---

## Why this spec exists

The level-1 dispatch is a keyword pass whose no-match fallback proposes **every** realized repo, and
each proposed repo costs a signed hand-off plus a paid level-2 LLM planning job. The approver — who
already edits the over-inclusive persona set at the same gate — cannot edit the repo set at all:
`dispatch.repos` is consumed as-is. And the sibling level-2 runs that fan out can each ask the **same
clarifying question**, answered by the **same human twice**, and plan from **different answers**.
[ADR 0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
is the decision record; this spec is its build order: ratify the repo set at the gate (and make the
no-match fallback visible so the edit is informed), coordinate questions dossier-scoped, and give a
dropped repo's already-cut work explicit withdrawal semantics from machinery that already exists.

## Start here

| Session | Task | What it does |
|---|---|---|
| A | [tasks/01](tasks/01-backend-ratified-repo-set-and-withdrawal.md) + [tasks/02](tasks/02-backend-dossier-scoped-question-registry.md) | **Backend, one sitting, both task files.** tasks/01: the approved payload's `ratified_repos`, touches from the ratified set, the cut-once fix, and drop → withdraw packet + cancel job. tasks/02: the dossier-scoped question registry — LLM-free linking, auto-resolve of linked duplicates, dossier-wide answer pre-seeding on replays. **tasks/01's criteria are verified in full before tasks/02 starts** — same backend surface (`_helpers.py`), zero migrations, so one sitting carries both. |
| B | [tasks/03](tasks/03-spa-repo-checkboxes-no-match-state-and-docs-reconcile.md) | SPA: repo checkboxes + the prominent no-match state on the level-1 card; the docs reconcile set; closes the spec. |

Session A is two task files, not one spec-sized dump: both are backend-only, neither carries a
migration, and each task's Evaluation Criteria are met and verified (with real signals) before the
next task in the session starts. No task may add a migration.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| D1 | May the intake approver edit the repo set at level-1 — repo checkboxes seeded from the dispatch (the `ratified_personas` pattern), or is the dispatch final? | ~~**Closed 2026-09-20** — ADR 0177 §1: yes, repo checkboxes seeded from `dispatch.repos`, hand-offs and `predicted` touches cut only for the ratified set; an empty ratified set is legal; the cut-once check ignores withdrawn packets. → VD1–VD4~~ |
| D2 | What guards the no-match full-roster fallback — surface it, fall back to nothing, or an LLM matching pass? | ~~**Closed 2026-09-20** — ADR 0177 §2: keep the fallback (over-inclusive is ADR 0094 §1's design), render "matched nothing — every repo proposed" as a prominent state on the card; the join stays LLM-free. → VD5~~ |
| D3 | How do clarifying questions coordinate across sibling level-2 runs of one dossier — a dossier-scoped registry, one shared run, or leave it? | ~~**Closed 2026-09-20** — ADR 0177 §3: a dossier-scoped registry — LLM-free normalized-text linking, auto-resolve of open duplicates with the same answer, dossier-wide pre-seeding of later replays; the per-repo run shape (ADR 0103 §5) and ADR 0108's routed-approval shape are preserved. → VD6–VD8~~ |
| D4 | When a repo's hand-off is dropped, what happens to its cut packet and its in-flight level-2 job? | ~~**Closed 2026-09-20** — ADR 0177 §4: the packet is **withdrawn** (`withdraw_packet`, reason naming the decision), its queued level-2 job is **cancelled** (`cancel_job`), an in-flight job **fails admission fail-closed** (non-`signed` packet); nothing resolved is reached; no new state. → VD9~~ |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **The level-1 approve payload gains an optional `ratified_repos`** (list of `repo_connection_id`s), alongside `ratified_personas` on `ApproveRequest`. Absent (or `null`) ⇒ the computed `dispatch.repos` stands, exactly like absent `ratified_personas`. Present ⇒ the approved set is filtered to ids that appear in `dispatch.repos` (an edit may restore or trim, never invent a repo the join did not propose — the same vocabulary rule `ratifiable_personas()` applies to personas). Hand-offs are cut **only** for the ratified set; the enqueue fan-out follows the cut. Owner/checks unchanged: PM or org-admin substitute, requester barred (ADR 0151 §1–§2). |
| **VD2** | **An empty ratified repo set is legal.** Zero hand-offs, zero level-2 jobs; `predicted` touches from the repo dimension write nothing; persona gates open as usual; the dossier still reaches close through the go/no-go. No 422, no confirmation dance. |
| **VD3** | **`predicted` `dossier_touches` are written from the ratified set.** Block/seam/section rows are computed from the dispatch but restricted to the ratified repos' realizations; a repo the approver struck writes no touch rows. The computed dispatch stays verbatim on the approval's `patch_data` for attribution. The ADR 0094 §5 benchmark therefore measures the *decided* plan against the *actual* — never the unedited proposal. |
| **VD4** | **The cut-once check considers only live hand-offs.** The "already has a hand-off" skip in `_approve_level_1_decision` filters out `status='withdrawn'` packets, so a repo whose hand-off was withdrawn and that is later re-added by a superseding level-1 gets a **fresh** hand-off and a fresh level-2 job. A live hand-off still cuts once (ADR 0103 §5 VD10 unchanged). |
| **VD5** | **The no-match fallback stays and becomes visible.** `compute_level_1_dispatch` is **unchanged** — no input, no model call, no confidence number; `over_inclusive: True` stays constant. When the dispatch's `note` reports the no-match fallback, the SPA level-1 card renders a distinct, prominent "matched nothing — every repo proposed" state (not the current folded-in scope string), directly above the repo checkboxes, so the VD1 edit is informed. |
| **VD6** | **A dossier-scoped question registry links duplicates.** When `_open_planning_question_gates` opens a new `planning_question`, it compares each of its questions (normalized: trimmed, case-, whitespace- and punctuation-insensitive — **LLM-free**) against the questions on **open** `planning_question` approvals of the same dossier; a match writes a `duplicates_approval_id` (+ question index) into the new approval's `patch_data`. A non-match changes nothing — today's behaviour is the fallback and costs nothing. |
| **VD7** | **Answering a linked question auto-resolves its open duplicates.** `_approve_planning_question` (and `_reject_planning_question`'s reject path) resolves every open `planning_question` approval that links to the one being answered, recording **the same answers, the same `resolved_by`, and a `resolved_via` reference** to the approval that carries the human's answer. The 422-on-empty-answers rule, the routed-persona shape, uncapped surfaced rounds and the refused `recycle` are all unchanged (ADR 0108 §1/§3/§6/§9). The duplicates' resolution does not re-trigger `_maybe_resume_planning` per sibling — the run-scoped resume condition is evaluated once per run exactly as today. |
| **VD8** | **Every planning replay is pre-seeded with the dossier's prior answers.** When `_maybe_resume_planning` (or the recycle replay) rebuilds the `--clarifying-answers` file, it walks **all resolved `planning_question` approvals on the dossier** (this run's and earlier rounds' — the round counter already spans the dossier), not just the current run's. Two repos can no longer plan one feature from inconsistent answers, even when no question text ever matched. |
| **VD9** | **Drop semantics, from existing machinery:** when a repo leaves the ratified set (a VD1 edit, or a superseding level-1 re-decision per ADR 0100 §6), its live `repo_handoff` packet is set to `status='withdrawn'` with a reason naming the level-1 decision that dropped it (`db.withdraw_packet`); its queued, unclaimed `level-2` job is cancelled (`db.cancel_job`); an in-flight job fails level-2 admission fail-closed on the non-`signed` packet (`require_admitted_packet`), exits non-zero, and writes no plan. Resolved history — a finished plan, a resolved gate — is never reached. No new status, table, or migration; nothing is deleted. |
| **VD10** | **The docs reconcile set moves with the build, in `tasks/03`:** workflow 02 rows 4 and 7 (the approve-form description and the question mechanics), `map/05`'s level-1 approve row and `map/03`'s level-1/level-2 flow rows, and `docs/product/approval-model.md`'s packet-status note (withdrawn reaches `repo_handoff` on a level-1 drop). Status ledgers get dated entries, never rewrites. |

## Existing System Fit — reuse, never duplicate

- **`withdraw_packet`** (`db_sqlite.py:4243`, mirrored in `db_postgres.py`) — the withdrawal verb;
  no new packet status is invented (ADR 0099 §1 defined `withdrawn`).
- **`cancel_job`** (`db_sqlite.py:1221`) — the existing job lifecycle verb; no job-withdrawal state.
- **`require_admitted_packet`** (`agent_core/packet_admission.py:162`) — the fail-closed admission
  that makes an in-flight job die honestly on a withdrawn packet; untouched.
- **`_withdraw_dropped_persona_gates`** (`_helpers.py:3773`) — the withdraw-not-delete precedent
  ADR 0177 §4 mirrors for packets.
- **`_open_planning_question_gates` / `_approve_planning_question` / `_maybe_resume_planning`** —
  the only places a `planning_question` opens, resolves, or replays; the registry extends them in
  place and creates no second writer (`submit_plan` stays the one plan writer).
- **`ApproveRequest`** (`_app.py:4096`) — gains one optional field; the route's dispatch branches
  stay shaped as they are.

## Review Notes — the regressions a naive reading passes

1. **Filtering `ratified_repos` through `dispatch.repos` is not optional.** Without it, an approve
   payload can mint a hand-off for a repo the LLM-free join never proposed — a human inventing
   dispatch output, and an admission later keyed to a connection with no slice. VD1's filter is the
   vocabulary rule, not a nicety.
2. **Withdrawal must not cascade into resolved history.** A repo that finished planning before the
   re-decision keeps its plan, its run and its `feature_spec`; only *live* packets and *queued* jobs
   are reached. A naive "withdraw everything for this repo" deletes provenance (ADR 0099 §4).
3. **Auto-resolve must not double-enqueue.** `_maybe_resume_planning` fires when a **run's** last
   pending question resolves. Resolving linked duplicates that belong to *other* runs must evaluate
   those runs' resume conditions once each — a naive loop over resolved siblings re-enqueues the
   same replay per duplicate.
4. **Pre-seeding must not resurrect withdrawn or killed rounds' answers.** Only resolved
   (`approved`/`rejected`-with-reason) questions on the dossier feed the answers file; a killed run's
   unanswered questions contribute nothing.
5. **The no-match state must not read as an error.** It is the designed over-inclusive fallback
   (ADR 0094 §1); the card states the fact and the edit answers it. No warning colour, no blocking
   affordance, no extra confirmation step.
6. **The headless path is untouched.** A `planning_question` opened for a dossier-bound run changes
   nothing for a non-dossier `agent-cli plan`: questions still print and exit 0 (ADR 0108 §7). The
   registry only ever looks at dossier-scoped approvals.
7. **No test-writing.** K7 holds — criteria are met with the existing suite plus structural checks;
   any new test file in a task is a defect in that task.

## API Contract

| Route | Change |
|---|---|
| `POST /api/approvals/{id}/approve` | Gains the optional `ratified_repos` on the body for `level_1_decision` gates (VD1); behaviour for every other gate type is unchanged. |
| Every other route | Unchanged — no new route family (K3), no new packet type (ADR 0108 §8), no migration. |

## Data Changes

None. `ratified_repos`, `duplicates_approval_id`, `resolved_via` and the withdrawal reason live in
existing JSON columns (`patch_data`, the packet's withdrawal reason) — no column, no table, no
migration.
