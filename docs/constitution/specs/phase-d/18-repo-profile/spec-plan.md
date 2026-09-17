# Spec Plan: The repo profile — a hosted per-connection execution contract, materialized never committed

**Unit:** D9 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-06 · unit D9 · stream `agent-context` · all six task files across three sessions (B1–B3), pytest 555 passed. [ADRs 0096–0098](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md); content and placement were settled 2026-09-05 (brainstorm + eight user decisions, [status/agent-context.md](../../../../status/agent-context.md)), now a built record. **Unit X3 still gates end-to-end verification against a private repo** — every criterion across all six tasks was verified against a public-shaped local checkout or a throwaway script instead. See [docs/status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) for the session-by-session real signals.

---

## Start here

The repo profile is a hosted, per‑connection document that tells a repo how to build, test and verify its code. It is drafted by subtracting against the mirrored docs, then edited freely by the customer in a web UI. On each run it is materialized into `.sdlc-agent/AGENTS.md` and never added to git. The profile is version‑hashed, not signed, and contains no block or seam identifiers. Staleness is signaled when a listed command cannot be invoked, and growth beyond the template only adds a run‑note.

  | Session | Task files | Migration | Why these two |
  |---|---|---|---|
  | **B1** | `01` + `02` | `0043` | `02` must exclude the folder `01` resolves, so the pair is one thought |
  | **B2** | `03` + `04` | none | Draft the document, then hand it to the customer — one document's life |
  | **B3** | `05` + `06` | none | `05`'s nudge consumes `06`'s classifier verdict |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-rename-and-retarget-the-connection-document.md) — rename `product_rules_override` → `repo_profile`, retarget `materialize`, collision rule | `0043` |
| [`02`](tasks/02-mirror-agents-and-claude.md) — mirror `AGENTS.md` / `CLAUDE.md` so the subtraction set and the contradiction check have an input | none |
| [`03`](tasks/03-the-drafting-pass-by-subtraction.md) — the five-section template and the input-gated drafting pass | none |
| [`04`](tasks/04-hosted-editing-and-the-settings-panel.md) — free customer editing, content-hash versions, the SPA panel | none |
| [`05`](tasks/05-precedence-injection-and-the-contradiction-nudge.md) — precedence in the header, the plugin `SessionStart` hook, the rare nudge | none |
| [`06`](tasks/06-staleness-classification-and-the-growth-note.md) — invocation-failure classification, the growth note, and the guardrail-writer / `ProductRules` change | none |

---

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD23 | Per-repo `build_command` / `test_command` come from ontology v2 and are **consumed, never re-decided** | ADR 0095 §2/§4 |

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

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
