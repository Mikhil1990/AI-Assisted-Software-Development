# Spec Plan: The repo profile — a hosted per-connection execution contract, materialized never committed

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D9 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/15](../15-documentation-mirror/spec-plan.md) / D7 (`doc_mirror_files` — becomes the subtraction set, its first real consumer) · [phase-d/13](../13-product-ontology-and-onboarding-interview/spec-plan.md) / D6 (`product_profiles`, the interview) · [phase-d/17](../17-product-brain-and-block-roster/spec-plan.md) `tasks/02` / D8 (**ontology v2's per-repo `build_command` / `test_command` — this spec consumes it and never re-decides its shape**)
**Supersedes the write path of:** [phase-3/05](../../phase-3/05-policy-guardrail-flow/spec-plan.md) `tasks/02` — the payload, the approval and the human gate survive; branch → commit → push → PR does not ([ADR 0097](../../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md))
**Governing ADRs:** [0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) (the artifact, its five sections, placement, precedence) · [0097](../../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md) (the guardrail writer, `policy_guardrail_pr`, `ProductRules`) · [0098](../../../../decisions/0098-repo-profile-staleness-is-an-invocation-failure-signal-riding-existing-runs.md) (staleness, the growth note). **Read all three before writing anything.**
**Status:** `built` · 2026-09-06 · unit D9 · stream `agent-context` · all six task files across three sessions (B1–B3), pytest 555 passed. [ADRs 0096–0098](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md); content and placement were settled 2026-09-05 (brainstorm + eight user decisions, [status/agent-context.md](../../../../status/agent-context.md)), now a built record. **Unit X3 still gates end-to-end verification against a private repo** — every criterion across all six tasks was verified against a public-shaped local checkout or a throwaway script instead. See [docs/status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) for the session-by-session real signals.

---

## Start here

- **What this delivers, in one sentence:** the document that tells a per-repo session how to actually
  build, test and verify *this* tree — hosted per repo connection, drafted by subtracting against the
  customer's own mirrored docs, edited freely by the customer with no gate, materialized into the
  working tree at `.sdlc-agent/AGENTS.md` on every run, and **never committed to their git**.
- **Read before writing anything:** [ADR 0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md),
  [0097](../../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md)
  and [0098](../../../../decisions/0098-repo-profile-staleness-is-an-invocation-failure-signal-riding-existing-runs.md)
  **in full**; this spec's **Review Notes**; the task file for the step you are on; and the last two
  entries of [status/agent-context.md](../../../../status/agent-context.md).
- **This is a three-session unit. Six task files, grouped into three sessions** (2026-09-05 —
  [CLAUDE.md §2](../../../../../CLAUDE.md) permits a spec to group its task files, and this spec does):

  | Session | Task files | Migration | Why these two |
  |---|---|---|---|
  | **B1** | `01` + `02` | `0043` | `02` must exclude the folder `01` resolves, so the pair is one thought |
  | **B2** | `03` + `04` | none | Draft the document, then hand it to the customer — one document's life |
  | **B3** | `05` + `06` | none | `05`'s nudge consumes `06`'s classifier verdict |

  **The group is the session unit — do not take more than the group.** Two conditions bind every one
  of them: **at most one migration per session**, and **each task file's Evaluation Criteria are
  verified in full before the next task in the group starts** — not batched to the end. `03` (the
  drafting pass) is the largest task in the unit; if B2 plainly exceeds one sitting, split it at the
  `03`/`04` boundary and say so — never mid-task.

  **Nothing is dropped by grouping.** Every task file's Steps and **every** Evaluation Criterion are
  executed exactly as written — the group changes *when* sessions end, never *what* is verified. And a
  grouped session writes **one** dated implementation-log entry naming **both** task files, their
  Steps, and both sets of criteria with their real signals ([ADR 0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)
  — one diary entry per session, not per task).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **≥558 passed**
  (2026-09-05 `CLAUDE.md` §8 baseline, inherited and not re-measured in Mode A) — say so before
  starting if yours differs.
- **The hard prerequisite:** unit **X3**. `RepoOnboarder._clone` runs a bare `git clone --depth 1`
  with no credential injection, so **a private repo cannot be onboarded at all**. Every task here is
  buildable and verifiable against a public repository or a local checkout; none of it is verifiable
  end-to-end against a private one until X3 closes. **Push scope is needed nowhere in this spec** —
  do not re-derive that question.
- **Out of scope, named so a task does not drift into it:** writing anything into the customer's git;
  a pull-request path of any kind; `BEGIN/END GENERATED` marker machinery; signing or ratifying the
  profile; naming a block, seam, seam identifier or consumer in the document; folder layout or a
  `file:line` inventory in the document; a scheduler or poller of any kind; rendering a `CLAUDE.md`;
  changing `agent_monitoring/staleness.py`; the hosted product how-to (artifact 2 — a later unit);
  anything in unit **D8**'s brain, roster or hand-off.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-rename-and-retarget-the-connection-document.md) — rename `product_rules_override` → `repo_profile`, retarget `materialize`, collision rule | `0043` |
| [`02`](tasks/02-mirror-agents-and-claude.md) — mirror `AGENTS.md` / `CLAUDE.md` so the subtraction set and the contradiction check have an input | none |
| [`03`](tasks/03-the-drafting-pass-by-subtraction.md) — the five-section template and the input-gated drafting pass | none |
| [`04`](tasks/04-hosted-editing-and-the-settings-panel.md) — free customer editing, content-hash versions, the SPA panel | none |
| [`05`](tasks/05-precedence-injection-and-the-contradiction-nudge.md) — precedence in the header, the plugin `SessionStart` hook, the rare nudge | none |
| [`06`](tasks/06-staleness-classification-and-the-growth-note.md) — invocation-failure classification, the growth note, and the guardrail-writer / `ProductRules` change | none |

---

## Problem

A per-repo session is told what to build by the hand-off and shown the code by the index, and then
guesses how to run it. The index sees a `Makefile`, a `package.json` with fourteen scripts and a
`pyproject.toml`; it cannot rank them and it cannot know that `make test` is stale. It shows a dead
module and a live one with equal confidence. It cannot know that `app/schemas/` is generated and that
CI silently reverts hand-edits. The predictable failure is not a wrong answer — it is a session that
edits a generated file, adds a route that never registers, and **reports green from a run that
skipped every test that mattered.**

Nothing we ship today carries those facts. `repo_connections.product_rules_override` physically holds
a document on the connection and `RepoOnboarder.materialize` writes it into the tree, but it carries a
mixed "product rules" starter — half of which is product-wide policy that belongs in the hosted how-to,
and a third of which (`§3`, the knowledge map) describes *our* indexes and is meaningless in a customer
tree.

## Planned Scope

The residue that neither the brain, the hand-off, the index nor the customer's own docs supply:
**commands, their preconditions, the local rules that rank or forbid what an index can only enumerate,
what must not be touched, and the exit code that means done.** Five sections, ~80 lines. Hosted per
connection, materialized per run, never committed. Drafted once by subtraction, owned by the customer
thereafter.

## Existing System Fit

| Built today | What this spec does to it |
|---|---|
| `repo_connections.product_rules_override` (+ `set_repo_connection_product_rules_override` in both backends) | **Renamed and retargeted.** It already is the mechanism; the change is a rename plus new contents plus a new destination path |
| `RepoOnboarder.materialize` writes `clone_dir/constitution/product/product-rules.md`, only when `not local_checkout` | Writes the collision-resolved `.sdlc-agent/AGENTS.md`, **including** for a local checkout — the case that most needs it |
| `discover_doc_mirror_files` / `DOC_MIRROR_TOPLEVEL_PREFIXES = ("readme","contributing","changelog")` | Gains `agents` and `claude`; a root `AGENTS.md` is invisible to the mirror today |
| `doc_mirror_files` ("nothing reads it yet, by design" — ADR 0075) | Becomes the **subtraction set**. First real consumer |
| `ProductRules` / `extract_rules_for_files` (keyword match, 100-line cap, Guardrails fallback) | Retargeted and collapsed to "return the file's lines"; `templates/pu_context.py`'s duplicate collapses with it |
| `_write_guardrail_rule_locked` (branch → commit → push → `gh pr create`) | Becomes a hosted profile update; the git half is removed |
| `policy_guardrail_pr` approval type | **No new rows.** Type stays readable; retirement recorded in three places |
| The ADR 0048 input-gated drafting pass | Reused unchanged, with one added instruction |
| `product_profile_answers` / ontology v2 `repositories[i].build_command` | **Consumed** as the seed for section 1. Not re-decided |
| `Settings/OnboardingPanel.tsx` `has_product_rules_override` row | Renames; gains the editor entry point |

## Data Changes

**One migration, `0043`** (D8's spec owns `0040`–`0042`; do not collide):

- `repo_connections.product_rules_override` → `repo_profile` (text, nullable, unchanged semantics).
- `repo_connections.repo_profile_version` — content hash of the current body, nullable.
- **No new table.** No `repo_docs` table, no ratification columns, no staleness columns.

## Contracts (proposed)

- `POST|PUT /api/orgs/{org_id}/repos/{repo_id}/repo-profile` — the customer's free edit. Org
  membership, **no approval row**, returns the new content hash.
- `GET` of the same — the body and its version, for the SPA editor and for the runtime's
  materialization step.
- The existing `POST .../product-rules` (`template` | `skip`) renames alongside the column and keeps
  its two actions.

## Risks & Open Questions

- **The headline risk is growth, not staleness** — the profile is the one document the customer can
  change with no gate, and every convention pushes it toward becoming a repo-local copy of the brain
  that drifts and is trusted. The only instrument is ADR 0098 §4's note, and it is deliberately weak.
- **The freshness signal is only as good as the commands actually run.** A lint command no run ever
  issues is never checked. Accepted, recorded, not fixed with a scheduler.
- **X3 gates end-to-end verification against a private repo.** Every task is verifiable against a
  public repo or a local checkout; none is verifiable against a private one.
- **Reach outside a platform session is given up.** A developer in a plain checkout sees nothing we
  wrote. ADR 0096 §7's nudge is the only partial recovery, and it is deliberately rare.

## Decisions Required Before Implementation

**None.** All decisions are closed by [ADR 0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md),
[0097](../../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md)
and [0098](../../../../decisions/0098-repo-profile-staleness-is-an-invocation-failure-signal-riding-existing-runs.md),
on top of the eight user decisions of 2026-09-05. **A task file that phrases any Verified Decision
below as a fork is a defect in the task file** — offering a coding model the cheap branch of a closed
decision guarantees the cheap branch.

## Verified Decisions

| # | Decision | Where |
|---|---|---|
| VD1 | The artifact is a **hosted** document, one per `repo_connection`, working name **repo profile** | ADR 0096 §1 |
| VD2 | It is `repo_connections.product_rules_override` renamed and retargeted — **not** a new store | ADR 0096 §1 |
| VD3 | One profile per connection, **not** per `scan_root`; a monorepo onboarded twice gets two | ADR 0096 §1 |
| VD4 | Five sections, ~80 lines, no `BEGIN/END GENERATED` markers; order and length are hygiene, not effect | ADR 0096 §2 |
| VD5 | It names **no** block, seam, seam identifier or consumer; no folder layout; no `file:line` inventory | ADR 0096 §2 |
| VD6 | Drafted by an ADR 0048 input-gated pass that **subtracts** against `doc_mirror_files` | ADR 0096 §3 |
| VD7 | `DOC_MIRROR_TOPLEVEL_PREFIXES` gains `agents` and `claude`; `.cursorrules` is an accepted gap | ADR 0096 §3 |
| VD8 | **Versioned by content hash, never signed, never ratified**, no staleness state, no approval gate | ADR 0096 §4 |
| VD9 | The customer edits it freely in the web app; **no approval row is ever created for an edit** | ADR 0096 §5 |
| VD10 | Materialized per run at `.sdlc-agent/AGENTS.md`; **never** `git add`, commit or push | ADR 0096 §6 |
| VD11 | Collision: `.sdlc-agent/` taken → `.sdlc-agent-vyomgrid/` → `-2`, `-3`, …; the chosen name is recorded on the run | ADR 0096 §6 |
| VD12 | The file is named `AGENTS.md`; **no `CLAUDE.md` is rendered** | ADR 0096 §6 |
| VD13 | Their `AGENTS.md` / `CLAUDE.md` is read and mirrored, **never written**; ours supersedes and says so in its own header | ADR 0096 §7 |
| VD14 | A genuine contradiction is surfaced to a human who updates **their** repo; the nudge is rare and never fires on "ours has more detail" | ADR 0096 §7, ADR 0098 §5 |
| VD15 | Materialization is the tool-neutral base path; the plugin `SessionStart` hook is an affordance and **no capability may live only there** | ADR 0096 §7 |
| VD16 | The guardrail writer becomes a **hosted profile update**; no branch, commit, push or `gh` | ADR 0097 §1 |
| VD17 | `policy_guardrail_pr` gets **no new rows**, stays readable, and its retirement is recorded in three places | ADR 0097 §2 |
| VD18 | `ProductRules` is **retargeted and simplified, not deleted**; `List[str]` contract unchanged; `templates/pu_context.py`'s duplicate collapses identically | ADR 0097 §3 |
| VD19 | The staleness check **rides existing runs**; no scheduler, no poller, never hosted | ADR 0098 §1, ADR 0015 |
| VD20 | Exit 127/126 and unresolvable invocations = stale profile; a test that ran and failed is **never** a staleness signal; ambiguity defaults to "the tests fail" | ADR 0098 §2 |
| VD21 | A stale profile is surfaced, never auto-corrected | ADR 0098 §3, ADR 0039 |
| VD22 | Growth check: **>150 lines** or a heading outside the template → a **note on the run**, never an `approvals` row, never a truncation | ADR 0098 §4 |
| VD23 | Per-repo `build_command` / `test_command` come from ontology v2 and are **consumed, never re-decided** | ADR 0095 §2/§4 |

## Constitutional Alignment

- **A5 / A7 — extend before create.** Every element renames or retargets built code. One migration,
  one renamed column, one added column, **no new table**.
- **K1 — a seam requires an ADR.** The three governing ADRs cover the changed seams (the connection
  document, the guardrail write path, the `ProductRules` contract). A seam this spec did not name is a
  stop-and-raise.
- **K7 — do not add tests unless asked.** Run the existing suite and report the real number.
- **K8 / N18 — no commit without being asked; no branch.** Doubly pointed here: this spec is *about*
  not writing to git.
- **§5 — external signal only.** Every Evaluation Criterion below is a command and its output.

## Success Criteria

1. `uv run pytest` passes at ≥ the recorded baseline after every task.
2. `grep -rn "product_rules_override" agent_core/ agent_monitoring/ vscode_extension/` returns **0**
   after `tasks/01`.
3. `grep -rn "constitution/product/product-rules.md" agent_core/ agent_monitoring/` returns **0** after
   `tasks/06`.
4. No `git commit`, `git push` or `gh pr create` remains reachable from the guardrail path:
   `grep -n "push\|pr create" agent_monitoring/api/_helpers.py` shows none inside the guardrail
   functions.
5. A local-checkout onboard produces `.sdlc-agent/AGENTS.md` in the tree and `git status --porcelain`
   shows it as **untracked** — never staged, never committed.
6. The drafted profile is ≤150 lines and carries exactly the five template headings.
7. `grep -rn "policy_guardrail_pr" agent_monitoring/` shows the type still readable and **no**
   creation site.

## Review Notes

*The regressions that pass a naive reading of the Success Criteria. Read these before implementing,
not at review time.*

1. **Materializing only for a hosted clone.** Today's write is guarded by `not local_checkout`. A
   naive port keeps that guard and the local path — the common one — silently gets no profile.
2. **`git add`-ing the materialized file.** The tree is the customer's. A helper that stages "new
   files" sweeps it in. Criterion 5 exists for exactly this and must be checked with
   `git status --porcelain`, not by eye.
3. **Deriving the profile from the mirror instead of subtracting against it.** Both read
   `doc_mirror_files`; only one is correct. Deriving maximises redundancy — the measured harm — and
   will look like a working feature.
4. **Re-adding an approval on the customer's edit.** It is the natural shape of every other write in
   this codebase and it directly violates VD9.
5. **Treating any non-zero exit as staleness.** It passes a happy-path test and marks the profile
   stale on every legitimately failing test suite. VD20's default is "the tests fail".
6. **Opening an approvals row for the growth check** because "finding" appears in the brainstorm.
   ADR 0098 §4 narrowed it to a note, deliberately and on the record.
7. **Retiring `policy_guardrail_pr` by deleting its handler.** Existing rows must still list, render
   and resolve. Only the *creation* site goes.
8. **Naming a seam in section 3.** An intra-tree import boundary is a local convention and belongs
   there; a `product_seams` row never does. The distinction is thin and easy to lose.
9. **Rendering a `CLAUDE.md` "for convenience".** VD12 forbids it, and it collides with a file
   customers commonly have.
10. **Putting a capability in the plugin hook.** VD15: the hook only points at the file. A behaviour
    reachable only through the Claude Code plugin breaks ADR 0031.
11. **The nudge firing on "ours has more detail".** It will fire constantly, become wallpaper, and
    take the genuine contradictions down with it.
12. **Keeping the 100-line cap or the Guardrails fallback in `ProductRules`** because the diff is
    smaller. Against an 80-line document both are silent data loss.
13. **Forgetting `templates/pu_context.py`.** Imported nowhere in-tree, shipped in the GitHub Action
    image — which is precisely why it will be missed and will drift.
