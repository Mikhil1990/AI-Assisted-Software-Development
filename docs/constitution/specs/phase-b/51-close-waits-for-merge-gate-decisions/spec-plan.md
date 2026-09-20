# Spec Plan: The closing gate waits for every live hand-off's merge-gate decision; the hold has no waiver

**Status:** `built` · 2026-09-20 · unit G9 · no migration; tasks/01 → 02 in one session — governing ADR [0179](../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md) (gap G9) · pytest 691 passed, 12 skipped (one run, at the end of Mode B, exit 0) · not verified: no real-browser pass over a live multi-repo org (SPA states shown against mocked `/api`), no Postgres run, `GET /api/dossiers/{id}` not exercised over HTTP (the helper it calls was), no live cloud/GitHub merge-gate flow
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** gap **G9** — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps still open* · **Stream:** `agent-context`
**Depends on:** the close gate (`_helpers.py::_maybe_open_closing_gate:3287`), the persona-gate pending map (`RATIFIED_PERSONA_APPROVAL_GATE:1344`), the built-ness read (`plan_submissions.py::ready_work`'s `built_packet_ids:334–340`), the merge-gate creators (`agent_core/cli/plan_build.py:1015–1020`, `_helpers.py::_approve_ui_review:1154`), the withdrawal machinery (`db_sqlite.py::withdraw_packet:4243`, ADR 0178) and the level-1 repo-set re-cut (ADR 0177 §1) — all built.
**Governing ADR:** [0179](../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md)
(read in full before any task). Also binding:
[0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md),
[0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md),
[0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md),
[0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md),
[0103](../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md),
[0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md),
[0152](../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md),
[0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md),
[0177](../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md),
[0178](../../../../decisions/0178-a-withdrawn-packet-records-why-and-no-longer-blocks-a-re-cut-hand-off.md).

---

## Why this spec exists

A two-repo feature can reach the closing go/no-go and close while one repo's `feature_build_pr`
decision is pending, rejected, or was never created — the close gate's pending-check walks only the
persona-gate types plus a legacy `feature_spec`, never the merge gate, and a repo that never built
has no merge-gate approval at all. Closing writes `actual` touches, opens drift checks and records
the experience entry that feeds the ADR 0094 §5 predicted-vs-actual benchmark — so the benchmark
can be recorded from a half-finished feature, the exact silent drift §5 forbids.
[ADR 0179](../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md)
is the decision record; this spec is its build order: extend the close gate's condition, compute
one per-repo merge-gate ledger, show it on the go/no-go card and on the dossier while close waits,
and reconcile the docs that describe the close.

## Start here

| Session | Task | What it does |
|---|---|---|
| A | [tasks/01](tasks/01-backend-close-condition-and-merge-gate-ledger.md) | **Backend, one sitting.** The close condition extended to live hand-offs' merge-gate decisions, and the one deterministic per-repo merge-gate ledger helper (the `built_packet_ids`-shaped read) that both the condition and the card consume. |
| B | [tasks/02](tasks/02-spa-ledger-rendering-and-docs-reconcile.md) | SPA: the ledger on the closing go/no-go card and on the dossier while close waits; the docs reconcile set; **the full-suite test run — once, at the end of Mode B, after all tasks are over (owner's instruction)**; closes the spec. |

One session, two task files: tasks/01's Evaluation Criteria are verified in full before tasks/02
starts (the SPA renders exactly the payload tasks/01 emits). No task may add a migration.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| D1 | Should close wait for every CUT hand-off to reach a terminal merge-gate decision — extend the existing pending-check (a), surface as staleness (b), or a signer-waivable hold (c)? | ~~**Closed 2026-09-20** — ADR 0179 §1/§5: (a) — the close gate holds while any live (non-withdrawn) `repo_handoff` on the dossier lacks a resolved `feature_build_pr`; an ordering precondition on when the existing second stop opens, not a third touchpoint (ADR 0094 §7's own conditional-gate wording), and a lifecycle precondition like section resolution, not a blocking edge (ADR 0039). No waiver — owner confirmed in-session; the release valves are the named human acts (record the decision, re-cut at level-1, kill the dossier). → VD1, VD2~~ |
| D2 | What is a hand-off's terminal state for this purpose — and what about a hand-off whose repo never produced ANY build run? | ~~**Closed 2026-09-20** — ADR 0179 §2: terminal = the `feature_build_pr` approval's `status` is no longer `pending` — `approved` (`approve`/`approve_with_conditions`), or `rejected` (verb `reject` or `kill`, reason mandatory). `hold` is NOT terminal (the row stays queued and ageing); `recycle` never applies to this type; a hand-off with no `feature_build_pr` at all (no build, failed build, pending/killed `ui_review`) is non-terminal. Built-ness is read the one way it is already read — a single pass over `runs` for succeeded `feature-build` runs keyed on the `feature_spec` packet id (`ready_work`'s `built_packet_ids` shape), never a second definition. "Merged" is never read (ADR 0153 §4). → VD3, VD4~~ |
| D3 | What closes a hand-off that will never build — a re-opened level-1 whose edited repo set drops the repo (a), a new `not_required`-style hand-off resolution (b), or nothing/kill the dossier (c)? | ~~**Closed 2026-09-20** — ADR 0179 §3: (a), already built (ADR 0177 §1/§4 + ADR 0178): the close condition reads the CURRENT live hand-off set, so a withdrawn hand-off stops holding close immediately. (b) is a third touchpoint in disguise (new decision, new object, new roster owner, superseding ADR to 0094 §7) and abandons a repo without correcting the level-1 picture; (c) stays available only for abandoning the whole feature. → VD5~~ |
| D4 | What does the go/no-go card show about the repos it closes over? | ~~**Closed 2026-09-20** — ADR 0179 §4: a per-repo merge-gate ledger, computed by one deterministic helper — repo (name + remote url), whether a build ran against its packet, the merge-gate state (`no build yet` / `build failed` / `ui_review pending` / `feature_build_pr pending` / decision recorded: verb + who + when + reason on reject/kill), and an aggregate line. While close is waiting, the same ledger is what the dossier shows as why (surfaced legibly, never timer-enforced — ADR 0039). → VD6, VD7~~ |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **The close condition gains the repo dimension.** `_maybe_open_closing_gate` returns early (no closing gate opens) while any `repo_handoff` packet with `subject_type='dossier'`, `subject_id=dossier_id` and `status != 'withdrawn'` has **no resolved `feature_build_pr` approval** on the dossier's runs. The existing checks — required sections, pending persona-gate types + legacy `feature_spec`, the two-`feature_scope` guard, the signer pick — are unchanged, as is everything downstream of the go/no-go's approval (`close_dossier`, `write_actual_touches`, `open_drift_checks`, `_record_experience_entry`, session close). |
| **VD2** | **The hold has no waiver.** No verb, payload field, route flag or config waives the VD1 hold. The ways out are exactly: a recorded merge-gate decision per live hand-off, a level-1 re-cut that withdraws the hand-off (VD5), or killing the dossier. |
| **VD3** | **Terminal is "decision recorded", explicitly.** A live hand-off's merge gate is terminal exactly when its `feature_build_pr` approval has `status='approved'` (verb `approve` or `approve_with_conditions`) or `status='rejected'` (verb `reject` or `kill`). `hold` keeps the gate non-terminal; `recycle` is refused on this type and never resolves it. The condition never reads GitHub merge state (ADR 0153 §4). |
| **VD4** | **Built-ness is read once, the existing way.** The condition and the ledger use one pass over `runs` — `action='feature-build'` and `status='succeeded'` keyed on the `feature_spec` packet id — the same read `ready_work`'s `built_packet_ids` performs, computed once per evaluation and shared by both consumers. No second built-ness definition, no per-approval rescan. |
| **VD5** | **The release valve is the level-1 re-cut, and the condition reads the current hand-off set.** Dropping a repo at level-1 (ADR 0177 §1) withdraws its packet with a reason (ADR 0178 §1); a withdrawn hand-off is outside VD1's condition immediately — no new resolution state, no `not_required` verb, no migration. An empty ratified repo set (ADR 0177 §1) is trivially compliant: zero live hand-offs, zero merge gates owed. |
| **VD6** | **One deterministic ledger helper serves condition, card and dossier.** A single LLM-free helper (ADR 0006) computes, per live hand-off: the repo connection's name and remote url; built-or-not (VD4's read); the merge-gate state — `no build yet` / `build failed` / `ui_review pending` / `feature_build_pr pending` / `decision recorded` with the verb, `resolved_by`, `resolved_at` and the `reason` when the verb was `reject` or `kill`; plus the aggregate (`N repos, M merge-gate decisions recorded`). The close condition is answered from this same computation — the gate and the display cannot disagree. |
| **VD7** | **The signer sees what they sign, and the waiting is legible.** When the closing gate opens, its card renders the VD6 ledger (the evidence the go/no-go signs over). While close is held, the dossier surface shows the same ledger as the reason close has not opened. No timer, no ageing escalation, no reminder job exists anywhere in the feature (ADR 0039). |
| **VD8** | **The docs reconcile set moves with the build, in `tasks/02`:** workflow 02 row 16 (the close step's condition and card), `docs/product/approval-model.md`'s close-gate description, `map/03`'s close row and `map/05`'s dossier payload row. Status ledgers get dated entries, never rewrites. |

## Existing System Fit — reuse, never duplicate

- **`_maybe_open_closing_gate`** (`_helpers.py:3287`) — the condition extends its existing
  pending-check in place; no second close gate, no new approval type.
- **`built_packet_ids`** (`plan_submissions.py:334–340`) — the built-ness read's shape is reused
  (a single `runs` pass), not imported across modules or duplicated with a new name.
- **`withdraw_packet` + the level-1 re-cut** (ADR 0177 §1/§4, ADR 0178) — the release valve;
  nothing new is built for it and its behaviour is not changed by this spec.
- **`feature_build_pr_urls`** (`_helpers.py:2983`) — the existing `run_id → pr_url` read shows the
  ledger's shape for approval-to-run joins; the ledger may reuse its join pattern.
- **`RATIFIED_PERSONA_APPROVAL_GATE`** (`_helpers.py:1344`) — untouched; the persona-gate
  pending-check and the new repo check are siblings in the same function, not a merged walk.
- **The approval card renderer** — the go/no-go card already renders `feature_scope` approvals;
  the ledger is additional payload on the same card, not a new card type.

## Review Notes — the regressions a naive reading passes

1. **The condition must read the CURRENT hand-off set at evaluation time.** A hand-off withdrawn
   after a level-1 re-cut stops holding close immediately; a naive "hand-offs seen at cut time"
   snapshot would hold close forever behind a dead packet (that is ADR 0178's bug wearing a new
   hat).
2. **"No merge-gate approval" and "pending merge-gate approval" are both non-terminal — do not
   collapse them in the card.** The signer's remediation differs (`no build yet` → get the repo
   built; `pending` → the Tech Lead decides). A ledger that says only "blocked" for both is the
   regression this spec exists to prevent.
3. **A `killed` merge gate must not read as "still pending" — nor as success.** It is terminal
   (VD3) and renders with its verb and reason; the aggregate counts it as a recorded decision.
   Close then opens, and the record honestly shows one repo's build was abandoned.
4. **The ledger's decision data comes from resolved approvals only.** A pending gate contributes a
   state, never a partial decision; `patch_data` is read only for fields this spec names, and a
   malformed `patch_data` renders as the state, never a 500 on the dossier route.
5. **The two-`feature_scope` guard and the signer pick are order-sensitive.** The new check sits
   with the section and persona-gate checks — before the `existing_scope`/`len >= 2` guards — so a
   held close never opens a second go/no-go, and a resolved-closing dossier never re-opens one
   because a hand-off was withdrawn after close.
6. **The dossier ledger must not slow the dossier route.** One pass over `runs` and one over
   approvals per render, the `ready_work` shape — not a per-hand-off scan.
7. **No test-writing.** K7 holds — criteria are met with the existing suite plus exact observable
   conditions demonstrated on a scratch org through the API/DB; any new test file in a task is a
   defect in that task. The full suite runs **once**, at the end of tasks/02, after all tasks are
   over (owner's instruction).

## API Contract

| Route | Change |
|---|---|
| `GET /api/dossiers/{id}` | Gains the VD6 merge-gate ledger in its payload (computed per render). |
| Every other route | Unchanged — no new route family (K3), no new approval type, no new verb, no migration. |

## Data Changes

None. The ledger is computed from existing rows (`packets`, `approvals`, `runs`, connections) at
read/evaluation time; nothing is stored, so nothing can drift from them.
