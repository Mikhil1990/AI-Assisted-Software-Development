# 0179. The closing gate waits for every live hand-off's merge-gate decision; the hold has no waiver

**Status:** Superseded by [0230](0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) — the app holds no merge decision; the close waits for none.
**Date:** 2026-09-20
**Unit:** gap **G9** ([unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Scopes:** spec [phase-b/51](../constitution/specs/phase-b/51-close-waits-for-merge-gate-decisions/spec-plan.md)
**Builds on:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§5 (the predicted-vs-actual benchmark — what a half-finished close corrupts) and §7 (the
two-touchpoint cap — what this decision must not break), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced — why the hold is a precondition, not a blocking edge),
[ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4 ("merged" is not observable to us; "merge-gate decision recorded" is), [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 (one owning persona per gate — untouched), [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§1/§4 and [ADR 0178](0178-a-withdrawn-packet-records-why-and-no-longer-blocks-a-re-cut-hand-off.md)
(the level-1 repo-set re-cut and packet withdrawal — the release valve this decision leans on),
[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§1 (the signer sees what they sign — the card content), [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§5 (built-ness is computed from `runs`, never from approval status alone).
**Does not re-open:** the two-touchpoint cap (ADR 0094 §7 — this adds no stop); our-servers-never-merge
(ADR 0153 §4 — the condition reads recorded decisions, never merge state); staleness-is-surfaced
(ADR 0039 — no timer, no cap, no auto-resolution is introduced); one owning persona per gate
(ADR 0151 §1); mark-ready queues nothing (ADR 0152 §4).

## Context

A multi-repo feature cuts one `repo_handoff` per repo, and each repo builds and merges separately
(workflow 02 rows 4, 10–15). The close gate —
`agent_monitoring/api/_helpers.py::_maybe_open_closing_gate:3287` — opens the final go/no-go once
every required SECTION is resolved (`_SECTION_RESOLVED_FOR_CLOSE`, sections 01/03/11/12/10) and no
pending approval of the PERSONA-gate types remains
(`RATIFIED_PERSONA_APPROVAL_GATE:1344–1349`, plus a legacy `feature_spec`). **A repo's
`feature_build_pr` merge gate and `ui_review` are in neither check.** Verified against the code on
2026-09-20:

- The pending-check walks only `(*RATIFIED_PERSONA_APPROVAL_GATE.values(), "feature_spec")`
  (`_helpers.py:3311–3316`). A pending, rejected or never-created `feature_build_pr` holds nothing.
- The merge gate is created only by a build (`agent_core/cli/plan_build.py:1015–1020`) or by
  approving `ui_review` after one (`_helpers.py:1154`). A hand-off whose repo never produced any
  build run has **no merge-gate approval at all** — so "no pending merge gate" is trivially true
  for a repo that was never built.
- A `feature_build_pr` approval is keyed to the build **run** (`create_approval(conn, run_id, …)`),
  and built-ness is already computed exactly one way: `ready_work`'s `built_packet_ids`
  (`plan_submissions.py:334–340`) — one pass over `runs` for succeeded `feature-build` runs keyed on
  the `feature_spec` packet id (ADR 0152 §5: computed from `runs`, never approval status).

Read plainly, a two-repo feature can reach the closing go/no-go and **CLOSE** — writing `actual`
dossier touches (`_approve_dossier_gate:3248` → `benchmark.write_actual_touches`), opening drift
checks, and recording the experience entry that feeds the ADR 0094 §5 predicted-vs-actual
benchmark — while one repo's PR decision is still pending, rejected, or never started. The
benchmark can then be recorded from a half-finished feature, which is exactly the **silent drift**
ADR 0094 §5 says the benchmark must never read as success ("low callbacks + `predicted ≠ actual` =
silent drift, which is the failure the count alone would have reported as a triumph" — here the
prediction is not even compared against a finished actual).

## Decision

### 1. Close waits for every live hand-off's merge-gate decision — an ordering precondition on the existing gate, not a new approval

`_maybe_open_closing_gate`'s existing pending-check is extended: the closing go/no-go does not open
while any **live** (non-`withdrawn`) `repo_handoff` packet on the dossier lacks a **resolved**
`feature_build_pr` merge-gate approval. This is an **ordering condition on when the existing second
stop may open**, in the same breath as the section-resolution check that already sits beside it —
it adds no approval, no card, no human, no queue.

**Why ADR 0094 §7's two-touchpoint law still holds, argued explicitly.** §7 caps *mandatory human
stops* — "a stop that every feature passes through" — and states its own boundary: *"a gate that
fires only on a condition — the `seam_change` callback, a staled ratification — is not a third
mandatory touchpoint."* This condition is the same class: it decides **when the second stop opens**,
never *who stops* or *how many stop*. The merge gate stays the Tech Lead's (ADR 0151 §1); the
go/no-go stays the Business Stakeholder's (or the PM fallback); the level-1 decision stays the
first stop. A feature where every repo's merge gate is already resolved passes through exactly the
two stops it passes through today. What changes is only that a feature whose repos are not done
cannot *reach* the second stop yet.

**Why this is a gate precondition (like sections), not a blocking edge (ADR 0039).** The close gate
already *enforces* section resolution before it opens — no cap, no expiry, no timeout-consent, and
nothing resolves a section on anyone's behalf. ADR 0039 governs two things: budgets on blocking
edges, and the enforcement of *staleness* (a signature signed against a version that no longer
holds). This condition is neither: it is the dossier's own lifecycle precondition, computed
deterministically from rows that exist (packets, approvals, runs), with no timer, no threshold, no
auto-resolution, and no mechanism that clears anyone's pending decision — the Tech Lead's merge
gate stays pending until the Tech Lead acts, exactly as before. Option (b) — surface the gap as
staleness and let close proceed — is rejected because surfacing does not stop the close, and the
whole defect is that close *proceeds*: the benchmark would still be recorded from a half-finished
feature with a polite warning beside it.

### 2. Terminal is "the merge-gate decision is recorded" — the full set, explicitly

Because our servers never merge (ADR 0153 §4), the condition reads **recorded decisions**, never
merge state. A live hand-off's merge gate is **terminal** exactly when its `feature_build_pr`
approval's `status` is no longer `pending`:

| State | Terminal? | Why |
|---|---|---|
| `approved` (verb `approve` or `approve_with_conditions`) | **yes** | the Tech Lead's go is recorded; the merge happens in GitHub under the customer's rules (ADR 0153 §4) |
| `rejected` (verb `reject`) | **yes** | the reason is recorded and posts to the PR as a blocker (ADR 0013); the feature owner decides to rework or re-cut |
| `rejected` (verb `kill`) | **yes** | an abandonment is a decision; the release valve (§3) or dossier kill handles the rest |
| `pending` after `hold` | **no** | `hold` leaves the row queued and ageing (ADR 0102 §1) — a held gate is an undecided gate; close keeps waiting |
| `recycle` | **no, and refused** | `recycle` never applies to `feature_build_pr` (ADR 0102 §2's packet check); the gate it re-asks stays pending |
| **no `feature_build_pr` exists** (no build run, a failed build, a pending or killed `ui_review`) | **no** | the merge gate is created only by the build or by approving `ui_review`; "absent" is the least-resolved state there is |

The **built-or-not** half of the last row reuses the one machinery that already answers it —
`ready_work`'s `built_packet_ids` shape (`plan_submissions.py:334–340`): a single pass over `runs`
for `feature-build` runs keyed on the `feature_spec` packet id, computed once per evaluation, never
a second built-ness definition and never a per-approval scan. A hand-off that never built is
therefore non-terminal by the same condition that catches a pending gate; the card (§4) names
*which* of the non-terminal states a repo is in, because "never built" and "Tech Lead is holding"
are different human problems.

**An empty ratified repo set is trivially compliant** (ADR 0177 §1): zero live hand-offs, zero
merge gates owed, the close condition passes on the repo dimension exactly as it passes today.

### 3. The release valve is the level-1 re-cut — no `not_required` resolution on a hand-off

A hand-off that will **never** build is closed by **re-opening the level-1 decision and dropping
the repo from the ratified set** — the mechanism ADR 0177 §1 built and ADR 0178 §1/§2 completed:
the packet is withdrawn with a reason naming the decision that dropped it, its queued level-2 job
is cancelled, its in-flight job fails admission fail-closed, and the close condition of §1 reads
the **current** live hand-off set, so a withdrawn hand-off stops holding close immediately.

Option (b) — a new explicit `not_required`-style resolution on the hand-off — is **a third
touchpoint in disguise**, argued out: it would be a new human decision on a new object, which means
a new owning persona ADR 0151 §1 must name (the PM? the Tech Lead? each answer re-litigates the
roster), a new verb surface on the packet type the system deliberately keeps cut-once (ADR 0103 §5
VD10), and a superseding ADR to ADR 0094 §7 — the exact cost §7 exists to force into the open.
Worse, it abandons a dispatched repo **without correcting the level-1 picture**: §01/§03 and the
`predicted` touches would keep saying the repo is in scope while the hand-off says otherwise —
the dossier would lie about its own plan. The level-1 re-decision keeps **one gate owning the repo
set it cut**: the same human act that cut the hand-off un-cuts it, the withdrawal reason names that
act (ADR 0178 §1), and the benchmark's `predicted` rows stay honest (they were written from the
ratified set, ADR 0177 §1). Option (c) — nothing; kill the whole dossier — remains available for a
feature that is abandoned outright, but it is not the answer for "one repo of three died": killing
throws away two finished repos' decisions to escape one.

### 4. The signer sees what they sign: the go/no-go card carries the per-repo merge-gate ledger

Per ADR 0113 §1 (the card shows the artifact it asks a person to sign), when the closing gate
**opens**, its card carries a per-repo merge-gate ledger, computed by one deterministic helper
(no LLM, ADR 0006), for **every live hand-off** on the dossier:

- the **repo** — connection name and remote url;
- whether a **build ran** against its `feature_spec` packet (the §2 built-ness read);
- the **merge-gate state**: `no build yet` / `build failed` / `ui_review pending` /
  `feature_build_pr pending` / **decision recorded** — with the verb, who resolved it, when, and
  the reason when the verb was `reject` or `kill`;
- an aggregate line: *N repos, M merge-gate decisions recorded*.

While close is **waiting** (no go/no-go card exists yet), the same ledger is what the dossier
surface shows as the reason close has not opened — which repos, which gate, what state. It is
**surfaced legibly, never enforced by a timer** (ADR 0039): no ageing colour band drives anything,
no reminder job exists, nothing ever resolves on the org's behalf. The ways out of the hold are
exactly the named human acts: record the pending merge-gate decision, re-cut the repo set at
level-1 (§3), or kill the dossier.

### 5. There is no waiver — owner's call, recorded

The hold of §1 is **not waivable by the go/no-go signer** (owner confirmed in the deciding session,
2026-09-20). A waivable hold re-opens the silent-drift path with a signature on it: the signer
would close over a pending merge gate, the experience entry and `actual` touches would still be
recorded, and the ADR 0094 §5 benchmark would read a half-finished feature as a completed one —
blessed, this time. Under queue pressure, a waiver that exists will be used, and §5's failure is
quiet exactly when it matters. The release valves of §3 are the sanctioned ways to close an
unfinished feature, and every one of them is a named human decision that leaves the record honest.
A waiver existing at all would also have to be rendered on the card (ADR 0113); none is specified.

## Rejected alternatives

- **Surface the gap as staleness instead of holding close (ADR 0039-shape, option b of the
  brief).** Rejected — §1: surfacing does not stop the close, and the defect is that close
  proceeds and writes the benchmark from a half-finished feature. ADR 0039 governs staleness of
  signatures and blocking-edge budgets; the dossier's lifecycle preconditions (sections, and now
  merge gates) are a different, already-established class the close gate has enforced since D5.
- **A signer-waivable hold (option c).** Rejected — §5, owner's call.
- **A `not_required`-style resolution on a hand-off (§3 option b).** Rejected — §3: a third
  mandatory-shaped touchpoint in disguise, needing a roster owner and a superseding ADR to 0094
  §7, and it abandons a repo without correcting the level-1 picture the benchmark measures against.
- **Nothing; kill the dossier when a repo dies (§3 option c).** Rejected as the *primary* path —
  it discards every finished repo's recorded decisions to escape one repo. It remains the
  blunt instrument for abandoning the whole feature.
- **Reading "merged" from GitHub.** Rejected — not observable to us (ADR 0153 §4); the condition
  reads the recorded decision only, and the A8 human merge in GitHub stays outside our state.
- **Treating `hold` as terminal.** Rejected — §2: a held gate is undecided; auto-progressing past
  it would be ADR 0039's rejected timeout-consent wearing a workflow hat.
- **A second built-ness definition for hand-offs.** Rejected — §2: `ready_work`'s `built_packet_ids`
  already answers "did this packet build" from `runs` in one pass (ADR 0152 §5); inventing another
  read is exactly the parallel-machinery failure N10 names.

## Consequences

- **`_maybe_open_closing_gate`'s pending-check gains the repo dimension**: live `repo_handoff`
  packets × resolved `feature_build_pr` approvals, joined through the §2 built-ness read. The
  close gate's own assignee, verbs and on-approve side effects (`close_dossier`,
  `write_actual_touches`, `open_drift_checks`, `_record_experience_entry`, session close) are
  untouched — nothing downstream changes.
- **The go/no-go card and the dossier surface gain the per-repo ledger** (§4) — a rendering and
  payload change, computed server-side by one deterministic helper; no new route family (K3), no
  new approval type, no migration (every input is an existing row).
- **A two-repo feature can no longer close with one repo unfinished.** The cost is honest waiting:
  a feature whose repos lag holds its go/no-go open, visibly, with the reason on the dossier. The
  ADR 0094 §5 benchmark stops being recordable from a half-finished feature — which is the point.
- **No new tests are specified** (K7): the criteria are demonstrated as exact observable conditions
  on the API and database, and the existing suite stays green.
- **The docs reconcile set moves with the build** (workflow 02 row 16, `approval-model.md`'s close
  section, `map/03`'s close row, `map/05`'s dossier payload row) — this ADR decides; those rows
  describe today's code until the code changes, per spec phase-b/51's task files.
