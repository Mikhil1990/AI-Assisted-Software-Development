# Spec Plan: Skills compiled from the experience of completed work

**Unit:** D18 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-10 · unit D18 · Stream `agent-context`. All four task files done across three sessions — **A** `01` (migration `0049` + `experience_entries` writes on close/kill/recycle), **B** `02` (migration `0050` + `wiki_pages`, `AUTHORED_PAGE_KEYS` guard, seed + read/PUT routes), **C** `03`+`04` (2026-09-10: `agent_core/skill_compiler.py` — the bounded input-gated class-C pass, handle-free, one call site, fail-open; `agent-cli compile-skills` job enqueued only by `closed`/`killed` experience writes; `agent_core/skill_materializer.py` + `hosted_client.get_compiled_skills` + `RepoOnboarder.run` wiring materializing compiled skills into `.sdlc-agent*/skills/`, per-agent fallback to the nine shipped `SKILL.md`, `.gitignore` `.sdlc-agent*/`, plugin version decoupled from skill content). All 22 Evaluation Criteria verified with real signals (the compile pass ran against a stub `LLMClient` and the hosted fetch against the in-process TestClient route — no live hosted deployment or real class-C model call this session; both stated in the impl log). **pytest 653 passed, 12 skipped** (unchanged; no new tests, K7). [ADR 0112](../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md); VD1–VD12. Mode A closed 2026-09-10 (docs lane, no code).

---

## Start here

The spec builds the WikiSkill learning loop: terminal dossier closes write **experience entries**, a bounded input‑gated pass compiles those entries into a single product‑wide **how‑to wiki**, and each agent’s `SKILL.md` is compiled from that wiki at runtime. This replaces the static, hand‑authored `SKILL.md` files with a dynamic, per‑agent view that reflects actual completed work. It enables agents to load learned procedures without a new plugin release and eliminates the current gap where no completed work ever feeds back into an agent’s skill set.

| Session | Task files | Migration | Why these together, or alone |
|---|---|---|---|
| **A** | [`01`](tasks/01-the-experience-entry.md) — a terminal close, a `kill` and every `recycle` write one `experience_entries` row; store functions in both backends; nothing reads them yet | **one** (`0049`) | **Alone, because of the migration.** Grouping it with `02` would put two migrations in one sitting, which is the rule `CLAUDE.md` §2 exists to prevent — the second always ships unverified |
| **B** | [`02`](tasks/02-the-product-wiki.md) — `wiki_pages`, product-scoped; pages 1–5 seeded authored, page 6 reserved for the compile; the nine `SKILL.md` seeded as `agent:<key>` scope; read routes + an admin-gated PUT for the five authored pages | **one** (`0050`) | **Alone, for the same reason.** It is also where `AUTHORED_PAGE_KEYS` — the structural guard the whole compile depends on — is built and proved raising, before anything can write against it |
| **C** | [`03`](tasks/03-the-compile-pass.md) — `agent_core/skill_compiler.py`, the bounded input-gated class-C pass that writes page 6 and the per-agent skills, enqueued at terminal close only · **+** [`04`](tasks/04-runtime-materialization.md) — the runtime fetches those skills and materializes them, the nine shipped files become the fallback, plugin version decouples from skill content | **none** | **Together, because `03` alone is inert:** it compiles skills that nothing ever loads. Same stranding argument [phase-d/26](../26-ui-review-and-security-compliance-gates/spec-plan.md) used for its own group B. Neither carries a migration, so grouping them breaks no rule |

---

## Review Notes

The regressions below pass a naive reading of the success criteria. **Read these now, not at review
time.**

1. **"A recycle is recoverable from `approvals`, so skip the write."** It is not.
   `_regenerate_recycled_packet` overwrites the packet the reviewer refused. The reason survives on the
   approval row; **what it was a reason about does not.** A reviewer greps `tasks/01` Step 4 for a
   write that happens *before* the regeneration call and fails the task if the order is reversed.
2. **A compile that edits pages 1–5 will look like an improvement.** It is the one thing VD9 forbids.
   The pass must not receive pages 1–5 as a writable target — passing them as *read* context is
   correct and intended; accepting a write for them is a task failure. Enforce structurally, not by
   prompt instruction.
3. **A `hold` will look terminal in the data.** `hold` leaves `approvals.status` as `pending` while
   writing `decision='hold'` — a writer keyed on "decision is not null" captures it. Key on the verb
   set, not on the presence of a verb.
4. **The compile will want a database handle.** Every previous distillation pass in this repo has been
   asked for one and refused it (`BaselineDeriver`, `packet_shape_review`). VD7's input gate is the
   test: if the pass can reach a row it was not handed, the gate is broken. A late import-time guard
   over the input dataclass's field set — `packet_shape_review.py`'s pattern — is the enforcement.
5. **A failing compile must never reach a user.** Dossier close is a human action mid-review
   (ADR 0049 §3's fail-open reasoning applies verbatim). If the compile is allowed to raise into the
   close path, a model outage blocks a business stakeholder's approve button. Best-effort everywhere.
6. **The materialized skill will look like a good thing to commit.** ADR 0096 §.gitignore treatment
   applies: materialized, never committed. A task that adds the compiled path to git has broken VD11.
7. **A tenant with no completed work must load exactly what ships today.** Zero experience entries ⇒
   zero page-6 pages ⇒ the seeded skill text ⇒ the nine files. Verify the empty case explicitly; a
   loop that degrades to a blank skill on a fresh tenant is worse than no loop.
8. **`incident` work has no dossier in some paths.** `runs.dossier_id` is nullable precisely because
   `change-impact` / `incident-learning` routinely have none ([migration 0048](../../../../../agent_monitoring/migrations/versions/0048_run_provenance.py)).
   The trigger is the **dossier**, not the run: an incident that is a work request (kind `incident`) has
   a dossier and qualifies; an ad-hoc run with no dossier produces no entry and that is correct, not a
   gap to patch.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| **VD5** | **The unit is a completed execution of a work type, not a closed label** (D-4). A label closing mid‑execution is not the trigger. The trigger is the dossier reaching a terminal state. |

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
