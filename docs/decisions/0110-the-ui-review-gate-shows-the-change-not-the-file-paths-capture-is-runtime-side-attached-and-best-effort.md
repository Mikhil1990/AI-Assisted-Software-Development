# 0110. The `ui_review` gate shows the change, not the file paths; capture is runtime-side, attached, and best-effort

**Status:** Accepted — **Stage A built** (2026-09-09); Stage B specified here and **not scheduled**.
**Date:** 2026-09-09
**Builds on:** [ADR 0109](0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
(the `ui_review` gate and its frozen UI-touching rule), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the hosted app never executes), [ADR 0073](0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
(evidence attaches, never merges), [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(fail-open reporting), [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
(durable customer content), [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(`repo_connections.repo_profile` and its versioning).
**Closes:** the flagship gap named at [docs/product/journeys.md § Journey 3](../product/journeys.md) — the last open
half of Journey 3.

## Context

[ADR 0109](0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md)
§4 opened a `ui_review` gate that asks the UX Designer *"does this look and behave as intended?"* and
answers it with a draft-PR link plus `patch_data.matched_paths` — **a list of file paths**.

The persona this gate routes to is non-technical by definition
([docs/product/personas.md](../product/personas.md)). A list of repository paths is not evidence they
can act on: it tells them *that* something changed and gives them no way to see *what*. They are
being asked a question they cannot answer, and the only two things they can do about it — approve
blind, or send it back blind — are both worse than not asking.

This is the last open half of Journey 3 in [journeys.md](../product/journeys.md), and it has been open
since the gate shipped. The 2026-09-09 UI legibility pass explicitly declined to close it with copy:
better words around a list of paths is still a list of paths.

## Decision

**The `ui_review` card shows the reviewer what changed, in their terms.** Four constraints bind how,
and they are settled — this ADR ratifies them rather than opening them.

### 1. Capture happens in the execution runtime, at build time — never in the hosted app

[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) is untouched and not narrowed.
`cmd_build` already holds the repository, the branch and `result.patch` at the moment it decides
whether to open the gate; that is the only place in the system where the material to render or derive
anything exists. The hosted app receives a finished artifact and stores it. It never clones, never
builds, never runs a customer's code.

### 2. Evidence **attaches** to the approval; it never merges into it

The same rule [ADR 0073](0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
set for the SRE reliability digest, applied to the same class of problem — and deliberately not a
second, parallel principle.

Concretely: `patch_data.matched_paths` is the frozen rule's own output and the record of *why this
gate opened*. Nothing here rewrites it, filters it, or replaces it. The derived summary arrives
**beside** it under its own key (`ui_evidence`), and the raw paths stay visible on the card behind a
disclosure. A reader who wants the paths still has them; they are no longer the answer to the
question being asked.

This matters beyond tidiness: the screen map in §4 is a *convention-based* derivation and can be
wrong. Letting it overwrite the authoritative list would make a presentation heuristic load-bearing
for an oversight decision, which is the shape [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§1 exists to refuse.

### 3. Capture is best-effort and never blocks the gate

If deriving or rendering the evidence fails for any reason, **the `ui_review` approval still opens**,
carrying a note that capture failed. Fail-open, the same shape as the run-report spool
([ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)).

The argument is one sentence: **a rendering bug must never block a merge.** The failure mode of a
strict capture is that a customer's release stops because our screenshot tool crashed — which is both
worse than showing paths and impossible to explain. The reviewer is told capture failed rather than
being shown a silently thinner card, so a persistent failure surfaces as a complaint instead of
degrading into "this feature never worked".

Note the asymmetry against §5 of ADR 0109, which is deliberate and not a contradiction: *whether the
gate opens* is fail-closed (over-inclusive matching, no inference), because a missed review is
silent and unrecoverable. *What the card shows* is fail-open, because a missing picture is visible
and recoverable.

### 4. Two stages. Stage A lands and proves itself before Stage B is scheduled

**Stage A — the screen map and the wording changes.** Cheap, no browser, no new dependency, and it
carries most of the value.

- **Screens, not paths.** Changed UI paths are grouped into the screens they affect, so the card says
  *"This changes the Approvals screen and Settings"* instead of listing six files. The mapping is a
  **frozen, convention-based, deterministic rule** in the style of ADR 0109 §5 — a path through a
  `pages`/`views`/`screens`/`routes` segment names a screen after its file; one through
  `components`/`widgets`/`layouts`/`partials` is shared furniture used across screens; a stylesheet or
  theme file is styling; anything else is reported as "other parts of the interface" rather than
  given an invented name. **No LLM, no scoring, no I/O.**
- **Wording changes, before and after.** User-facing string literals removed and added in the same
  hunk are paired positionally and shown as *"'Reject' becomes 'Send back'"*. Pairing is positional
  and never fuzzy: when the counts do not match, the strings are reported as added and removed
  separately rather than guessed into pairs.

Both are pure functions of the diff `cmd_build` already holds.

**`agent_core/ui_touching.py` is not touched.** Its rule is frozen and deliberately over-inclusive
(ADR 0109 §5); this consumes `changed_paths_in_patch` and the matched paths it produces, and the new
mapping lives **alongside** it in its own module. Narrowing it, or adding inference to it, would
change *whether a human reviews* — a different decision from *what that human is shown*.

**Stage B — screenshots.** Expensive, and scheduled only once Stage A is in real use.

- **Opt-in per repo.** The repository declares how to build and serve itself and which routes matter,
  carried on `repo_connections.repo_profile` — the column and its versioning already exist
  ([ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)). **No declaration ⇒
  no screenshots ⇒ the gate behaves exactly as Stage A.** We never guess how to run a customer's
  application.
- **Captured before/after pairs are durable customer content**, stored the way `doc_mirror_files`
  already stores it ([ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)),
  which is an existing named exception to ADR 0015 rather than a new storage concept. Size is
  bounded, with the `413` bound on `POST /api/packets/upload` as the precedent.

### 5. This does **not** close ADR 0109 §5 / VD7's per-repo UI-path override

Stated explicitly, because Stage B's `repo_profile` configuration is adjacent to that deferral and
straddling it would leave two half-answers.

**VD7 stays open, on its original condition** (an org whose UI lives at paths the frozen rule cannot
match, or a real false-positive complaint). The two are different decisions about different things:

| | VD7's deferred override | Stage B's `repo_profile` declaration |
|---|---|---|
| Decides | **whether the gate opens** | **what the card shows** once it has opened |
| Absent ⇒ | the frozen rule decides, as today | no screenshots; the gate is unchanged and still opens |
| Failure if unconfigured | fail-**open** on a review boundary — the shape VD7 refused | a thinner card |

Because an unconfigured repo under Stage B still opens the gate and still gets the Stage A screen
map, Stage B's configuration does not carry the fail-open risk that made VD7 wait. Nothing here is
evidence for or against the override, and Stage B must not be read as having quietly granted it.

### Rejected alternatives

- **Render the diff itself on the card.** Rejected: a unified diff is the thing the persona cannot
  read. It is already one click away on the PR.
- **An LLM pass summarising what the change looks like.** Rejected for the reason ADR 0109 §5 gives
  for the sibling decision: a model call in the path of a human oversight decision, unreproducible
  and ungreppable. The screen map is a convention table; anyone can check it against a path by hand.
- **Screenshots first, skipping Stage A.** Rejected: it is two to three sessions of runtime capture,
  upload path, storage, card UI and a repo-profile field, and it delivers nothing until all of it
  works. The screen map is one session and removes most of the "I cannot answer this" problem.
- **Inferring the run/serve command from the repo (a `package.json` script, a Dockerfile).** Rejected
  under Stage B: guessing how to execute a customer's application is exactly what §1 refuses to do,
  and a wrong guess runs their code in a way they did not authorise.
- **Blocking the gate until capture succeeds.** Rejected — §3.

## Consequences

- `agent_core/ui_change_summary.py` is new, pure, and I/O-free; `agent_core/ui_touching.py` is
  unchanged. Both are frozen convention tables, changed by editing them.
- `cmd_build` attaches `ui_evidence` to the `ui_review` approval's `patch_data`, inside a guard that
  cannot raise. `matched_paths` keeps its meaning and its position.
- `Approvals.tsx` leads the `ui_review` card with the screens and the wording changes; the raw paths
  move behind a disclosure whose `open` is a **constant**, so the card renders identically for every
  viewer ([ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)/[ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)).
- Card copy lives in `agent_monitoring/frontend/src/copy.ts`, not inline.
- No migration. `patch_data` is an opaque JSON column, and a `ui_review` row written before this
  simply has no `ui_evidence` key — the card falls back to the paths.
- [journeys.md](../product/journeys.md) Journey 3's open half is closed by Stage A for the
  "what changed" question. Stage B remains the answer to "show me the pixels", and is unscheduled.
- ADR 0109 §5 / VD7 is **unchanged and still open** — §5 above.
