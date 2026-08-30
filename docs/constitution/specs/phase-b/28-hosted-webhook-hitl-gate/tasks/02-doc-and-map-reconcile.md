# Task 02 — doc + map reconciliation, Status flip

**Spec:** [phase-b/28](../spec-plan.md) · **Unit:** R11 · **Stream:** `deployment` · **Mode B**
**State:** ✅ built 2026-08-31 (docs only) · ran with task 01 in the same session

---

## ⚠️ Before you start

- Task 01 must be `built` and verified. This task writes **no product code** — only docs, the
  `map/` graph, and the Status line.
- The behaviour being documented: the hosted GitHub-PR path is now **analysis-and-gate** — the
  `impact-pr` job parks at a `pr_review` approval; the decision posts one sticky PR comment via a
  follow-on `impact-pr-publish` job; the platform never blocks the merge
  ([ADR 0064](../../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)).
- Do not re-narrate the ADRs — link them. Status ledgers are dated; append, never rewrite.

---

## Steps

1. **`docs/architecture/06-runtime-view.md` — Scenario E.** Rewrite the hosted webhook path so it
   ends at the `pr_review` gate, not a posted comment: PR event → catcher enqueues → `impact-pr`
   worker runs PU → CIA → **creates a pending `pr_review` approval, run `success`, no comment** →
   a member approves/rejects in the inbox → `impact-pr-publish` posts the one sticky comment.
   Cross-link ADR 0012, ADR 0026, ADR 0064.

2. **`docs/architecture/06-runtime-view.md` — Scenario G** (rejection reaches the PR): note that
   for the hosted path the blocking comment is posted by the `impact-pr-publish` worker job using
   a GitHub App installation token, not the `gh` CLI path the local flow uses.

3. **`docs/architecture/11-risks-and-technical-debt.md`** — the entry flagging "two flows with
   different human contracts under one architecture" (the one ADR 0012 was raised against): mark
   it **resolved by R11 / phase-b/28**, dated, with a one-line summary. Add a short new note if
   one is warranted for the P7 dependency (the `impact-pr` job's `org_id` is the Model B
   `tenant_id`; a gate whose tenant has no hosted org is invisible — surfaced, not lost).

4. **`docs/status/not-built.md`** — rows **44** and **87** ("Hosted webhook path has no HITL
   gate" / "Hosted webhook path dashboard HITL gate"): strike through / mark **✅ Built
   2026-08-31 — phase-b/28 (unit R11), [ADR 0064](../../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)**,
   one sentence on the shape (parks at a `pr_review` gate; decision posts one comment; no merge
   block). Follow the existing "~~…~~ **✅ Built …**" convention used for the ADR 0013 row.

5. **`docs/constitution/product/map/01-feature-map.md`** — the F-row(s) for the Model B / hosted
   PR path: update the flow to end at the `pr_review` gate + `impact-pr-publish`. Add
   `agent_core/pipeline.py::run_model_b_pr_publish` and `create_pr_review_approval` to the
   feature→file rows.

6. **`docs/constitution/product/map/03-runtime-flows.md`** — the Scenario-E / R6-area runtime
   flow: replace "posts sticky comment inline / in the worker" with the parks-at-gate →
   decision → `impact-pr-publish` sequence. Remove any remaining "analysis-and-report" wording
   for the hosted PR path.

7. **`docs/constitution/product/map/05-surface-map.md`** — §1: add the `impact-pr-publish` row
   (worker-facing, enqueued only, no credentials, argv `--approval-id --decision {approve,reject}`).
   §6 / §6.1 (the adapter/trigger contract table): note that the `impact-pr` job now terminates at
   a `pr_review` approval rather than a PR comment; the comment is a downstream job.

8. **`docs/constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md`** — Functional
   Behavior / the PR-path scope row: reconcile to "enqueues `impact-pr`; the job parks at a
   `pr_review` gate (phase-b/28), the sticky comment is posted on the human decision". Do not
   reopen phase-1/07's Status (it is a review baseline).

9. **Ledgers.** `docs/status/deployment.md` — dated entry: unit R11 built, ADR 0064, tasks 01+02,
   pytest before/after, files touched, what is unverified (a live cloud PR delivery — no deployed
   receiver yet, unit R1 `tasks/03`; the P7 identity assumption).
   `docs/status/phase-b-implementation-log.md` — the §2.3.1 entry (date, spec, task, steps,
   per-criterion signal, test count before/after, files, next).
   `docs/status/direction-wedge.md` — already has the Mode A line from this session; add the
   *built* line.

10. **Status + rollup.** Flip the spec-plan `**Status:**` line to
    `built · 2026-08-31 · unit R11 · pytest <n> → <m>` (keep the ADR + VD references).
    Run `uv run python scripts/spec_status_rollup.py --check` → exit 0 (the Stop hook also runs
    it). Confirm `specs/README.md`, `not-built.md` generated block, `unit-catalog.md` generated
    block, and CLAUDE.md §8 regenerate consistently.

---

## Evaluation Criteria (measured)

| # | Criterion | Signal |
|---|---|---|
| 1 | Scenario E is analysis-and-gate | `grep -n "sticky" docs/architecture/06-runtime-view.md` — the hosted path para no longer says the run posts a comment before a decision; it references the `pr_review` gate |
| 2 | Risk entry closed | `11-risks-and-technical-debt.md` "two human contracts" entry marked resolved by phase-b/28, dated |
| 3 | not-built rows struck | `not-built.md` rows 44 + 87 show "✅ Built 2026-08-31 — phase-b/28" |
| 4 | map reconciled | `map/05` §1 has the `impact-pr-publish` row; `map/01` + `map/03` hosted-PR flow ends at the gate; no "analysis-and-report" wording left for that path (`grep -rn "analysis-and-report" docs/constitution/product/map/`) |
| 5 | phase-1/07 reconciled | its Functional Behavior / PR-path row names the `pr_review` gate; Status line unchanged |
| 6 | Ledgers appended | dated entries in `deployment.md`, `phase-b-implementation-log.md`, `direction-wedge.md` |
| 7 | Rollup clean | `scripts/spec_status_rollup.py --check` exit 0; spec Status line `built`; generated blocks consistent across `specs/README.md` / `not-built.md` / `unit-catalog.md` / CLAUDE.md §8 |

---

## Result (2026-08-31)

All 7 criteria met.

- `06-runtime-view.md` Scenario E rewritten to analysis-and-gate (parks at `pr_review`, decision →
  `impact-pr-publish` posts the one comment); Scenario G prose updated for the Model B installation-token
  mechanism + "run marked `rejected`"; `11-risks-and-technical-debt.md` "hosted webhook path has no
  HITL gate" section marked **RESOLVED 2026-08-31 (unit R11)** with the P7 residual, and the L39
  "ADR 0012's hosted HITL gate … not yet built" line updated.
- `not-built.md` — both rows (the short "Specs not finished"-adjacent row and the long "dashboard
  HITL gate" prose row) struck through as **✅ Built 2026-08-31 — phase-b/28**.
- `map/01` F9 (Types / Core / Persists / Escalates / F11 Gap), `map/03` PR-path flow steps 4–5,
  `map/04` §3 (`job_id` note) + §4 (new `type='pr_review'` payload block), `map/05` §1 (`impact-pr`
  + `impact-pr-publish` rows) + §6.1 (row-1 downstream note) — all reconciled.
- `phase-1/07` Functional Behavior diagram + scope row 10 (→ ✅) + the ADR 0012 risk line.
- Ledgers: `phase-b-implementation-log.md`, `deployment.md`, `direction-wedge.md` dated entries.
- `spec_status_rollup.py --check` clean; spec Status `built`; `specs/README.md` row 28 +
  `unit-catalog.md` generated block + CLAUDE.md §8 regenerated.
