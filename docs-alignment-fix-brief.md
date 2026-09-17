# Fix brief — align the docs to ADR 0149: two authored workflow explanations, one truth per fact

**Hand this file to the coding tool, together with `docs-workflow-review-report.md`.** The review
report is the **evidence base** (findings F1–F12 with file:line proofs); this brief is the
**instruction set** (what to change, in what order, and what is closed). One docs-lane session,
maintenance skills `/docs-truth-check` + `/code-docs-align` + `/docs-simplify`, stream
`stakeholder-sync`. Follow the ground rules and loop order in `.claude/skills/README.md`.

---

## 1. Objective

Every doc that touches **where work runs** agrees with [ADR 0149](docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) or is explicitly marked as describing today's not-yet-updated code; the two experienced workflows (the report's Pattern A — repo side, Pattern B — work side) each get **one authored explanation** in the right layer; and each fact stated in several places is collapsed to the single home named in the report's §F11 table. Text gets shorter, not longer: every consolidation pass deletes or redirects, never restates.

## 2. Read before anything (in this order)

1. [ADR 0149](docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) in full — including §4 (persona-gated drafting, **not yet enforced**), §6, the attribution note, deferred items 1–3.
2. `docs-workflow-review-report.md` in full — §1 is the map of every section you will touch; §2's findings are the worklist; §F11's table is the consolidation plan.
3. `deployment-model-workflow-audit-report.md` — for what is actually built today (F2/F3/F6/F7 remain open bugs). Do not re-derive it.
4. CLAUDE.md §6 (docs layering law) and the guardrails. `docs/archive/` is never a source and never a reconcile target.
5. The last two entries of `docs/status/direction-wedge.md`.

## 3. Decisions already made (closed — do not re-open, do not ask again)

- **D1 — ADR 0149 is the target truth for where work runs.** No standing doc may present the removed mechanisms (`deployment_model`, `execution_mode`, company mode, Model A/B as a live split, the local onboard command as *the* flow) as the design going forward. Where a doc describes today's still-built behavior, it stays factually correct about today **and** gains a dated decision marker naming ADR 0149.
- **D2 — Two authored explanations get written, in the architecture layer, to ADR 0149's target:**
  - **Pattern A (repo side):** a new scenario in `docs/architecture/06-runtime-view.md` — connect → read access granted → our servers read against a per-run clone → brain, derived sections, generated repo docs, repo profile built and updated (push, re-read, manual refresh) → the local checkout is needed only for a developer writing code. Every clause the code doesn't do yet carries a **decided-not-built** marker + pointer to the ADR 0149 unit (D5).
  - **Pattern B (work side):** Scenario B in the same file is **rewritten** to the 0149 shape — request with a kind → level-1 intake → ratified persona gates → non-code steps on our servers against the per-run clone → code written only by a developer's Claude Code and *submitted* to the app (never queued as a hosted `build`) → close / go-no-go / compiled skills. Persona-gated drafting is marked *decided, not yet enforced* (ADR 0149 §4); the built gates stay marked ✅ as they are today.
- **D3 — One truth per fact, per §F11's "single home" column.** Duplicates are deleted and replaced with a link. Never a third copy.
- **D4 — Help pages do not lie in either direction.** `docs/help/onboarding.md` and `docs/help/connect-your-repo-and-cloud.md` keep describing today's connect flow (the code still works that way), but gain one short dated notice each: "ADR 0149 (2026-09-17) removes the local/hosted per-repo choice — this page updates when that code work lands." They are **not** rewritten to the target now.
- **D5 — ADR 0149's code work gets an owner.** A new unit in `docs/roadmap/unit-catalog.md` (next free unit id; done-condition = the ADR's own *Removed*/*Changed* lists implemented and verified) plus a one-line row in `docs/status/not-built.md`. The docs changes in this brief are **not** that unit — they are docs-only and land now.
- **D6 — Glossary disambiguates.** The `Model A / Model B / Model A′` entry is rewritten as **retired** (superseded for where-work-runs by ADR 0149; historical PR-review-path meaning named), and gains a separate entry for the *session* Mode A / Mode B (decision vs implementation) so the two stop being confused (report F8).
- **D7 — CLAUDE.md is updated in place where it routes or states:** §6's onboarding row drops "local mode"; §8's settled bullet "the hosted app never executes — ADR 0015" is reworded to the amended posture with the ADR 0149 pointer. No other CLAUDE.md edit.

## 4. Steps, in order (one migration-free docs session; stop if it exceeds one sitting and hand off)

1. **Unit + row first** (D5): `docs/roadmap/unit-catalog.md` new unit + `docs/status/not-built.md` row. This unblocks everything else being honest about "not built yet."
2. **Write Pattern A's scenario** in `docs/architecture/06-runtime-view.md` (D2, first bullet). Also add the one disambiguating sentence to Scenario C ("this is the internal substrate onboarding, not customer repo connection" — report F10).
3. **Rewrite Scenario B** to the 0149 shape (D2, second bullet). Keep the built/not-built legend honest: `cmd_build`-opens-`ui_review` etc. are built; "the app queues the build" is removed-by-decision.
4. **Glossary** (D6), then **CLAUDE.md** (D7).
5. **Vision pointers:** one-line supersede notes at `product-vision.md` §9 (:209–211), `objective.md` (:35–53, :177), `item-list.md` (:16 — already says legacy; add the 0149 pointer), `future-activities.md` §D (:167–168 — mark the "never hosted" clause as unsettled under 0149, per report F12; do not resolve it here).
6. **Help + product-lane fixes:** the dated notices on `onboarding.md` and `connect-your-repo-and-cloud.md` (D4); fix the one sentence in `docs/help/roles-and-reviews.md` :18 ("produce the change" → the 0149-true version: agents plan and gate, a developer's Claude Code writes the code, everything lands back in the app).
7. **Redundancy pass (report F11):** delete/redirect the duplicate copies the table marks safe to consolidate **now** — the duplicated local-onboard-command blocks inside `onboarding.md` (keep one), the A/B-choice explanation in `connect-your-repo-and-cloud.md` (link to `onboarding.md`), the "hosted app never executes" restatements (single home in architecture, links elsewhere). Copies whose removal would change what today's reader can act on wait for the ADR 0149 unit's own docs close-out — list any you defer, with the reason, in the hand-off.
8. **Close the loop:** every section the `docs_sync` hook names is reconciled; **one** dated entry in `docs/status/stakeholder-sync.md` (this is not a direction change — no `direction-wedge.md` line); nothing between `<!-- BEGIN/END GENERATED -->` markers is hand-edited.

## 5. Constraints

- Docs only. No code changes, no tests (K7), no commit/push (K8), no branch (N18), no ADR edits (append-only — if a genuine new decision surfaces, stop and raise it; the F12 execution question is already deferred by ADR 0149 and stays deferred).
- Never edit the core constitution (N14); never read answers from `docs/archive/`.
- Do not shorten by deleting decisions: a passage that carries a *decision* (an ADR's job) is linked, not merged into prose.

## 6. Verification (external signals, not self-report)

- `grep -rn "deployment_model\|execution_mode\|Model A\|Model B\|A-prime" docs/ --exclude-dir=archive --exclude=decisions --exclude=status --exclude=specs` — every remaining standing-doc hit is either the glossary's retired-terms entry or carries the ADR 0149 pointer. Paste the residual list.
- Both new/rewritten scenarios contain the string `decided-not-built` (or the repo's chosen equivalent) wherever they state unlanded behavior, each with the ADR link.
- `docs/constitution/product/map/` rows: unchanged (no surface, contract or module edge moved — this session touches `docs/` narrative only). Say so explicitly in the log entry.
- Each edited file's `docs_sync` reconcile set is done; one dated `stakeholder-sync.md` entry with: findings addressed by report ID (F1–F12), files touched, anything deferred and why.

## 7. Open items this brief deliberately leaves for the owner (do not guess)

1. Whether Scenario C's internal onboarding gets renamed (not just disambiguated) — cosmetic, owner's call.
2. The F12 question (may our servers run the customer's build/test commands for the repo-profile staleness check?) — belongs to the ADR 0149 deferred session, not here.
3. The ADR 0149 unit's scheduling and its exact unit id — D5 records the unit; picking when it runs is the owner's.

## 8. Unverified / inherited limits

All limits stated in `docs-workflow-review-report.md` §4 carry over: no MCP graph was used for discovery (ripgrep instead), the audit's runtime claims were taken as read, and VS Code extension docs were grep-covered only. Nothing in this brief requires re-verifying those to proceed.
