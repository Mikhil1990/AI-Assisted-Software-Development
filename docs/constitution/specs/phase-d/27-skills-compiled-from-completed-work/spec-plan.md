# Spec Plan: Skills compiled from the experience of completed work

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D18 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** nothing unbuilt. It promotes P5's session digest ([ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md), spec [phase-d/09](../09-session-and-org-context-memory/spec-plan.md), built 2026-08-29), reads D12's decision verbs ([ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md), built 2026-09-06), fires on D15's `dossiers.work_kind` ([ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md), built 2026-09-07), and reuses D9's materialization path ([ADR 0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md), built). **Independent of D14, D16 and D17** — any order.
**Governing ADR:** [0112](../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md). **Read it in full before writing anything — §3, §5, §6 and §8 are the four places a task will look like it may take a cheaper branch and may not.**
**Status:** `built` · 2026-09-10 · unit D18 · Stream `agent-context`. All four task files done across three sessions — **A** `01` (migration `0049` + `experience_entries` writes on close/kill/recycle), **B** `02` (migration `0050` + `wiki_pages`, `AUTHORED_PAGE_KEYS` guard, seed + read/PUT routes), **C** `03`+`04` (2026-09-10: `agent_core/skill_compiler.py` — the bounded input-gated class-C pass, handle-free, one call site, fail-open; `agent-cli compile-skills` job enqueued only by `closed`/`killed` experience writes; `agent_core/skill_materializer.py` + `hosted_client.get_compiled_skills` + `RepoOnboarder.run` wiring materializing compiled skills into `.sdlc-agent*/skills/`, per-agent fallback to the nine shipped `SKILL.md`, `.gitignore` `.sdlc-agent*/`, plugin version decoupled from skill content). All 22 Evaluation Criteria verified with real signals (the compile pass ran against a stub `LLMClient` and the hosted fetch against the in-process TestClient route — no live hosted deployment or real class-C model call this session; both stated in the impl log). **pytest 653 passed, 12 skipped** (unchanged; no new tests, K7). [ADR 0112](../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md); VD1–VD12. Mode A closed 2026-09-10 (docs lane, no code).

---

## Start here

- **What this delivers, in one sentence:** the WikiSkill learning loop for the **constitution + skills**
  pile — a terminal work execution writes an **experience entry**, a bounded input-gated pass distils
  those entries into **one product how-to wiki**, and each agent's `SKILL.md` becomes a **compiled view**
  of that wiki, fetched and materialized at runtime instead of shipped frozen in the plugin.
- **What is genuinely absent today, verified 2026-09-10:**
  1. **Nothing feeds completed work back into what an agent loads.** Nine
     `claude_plugin/skills/*/SKILL.md` are hand-authored and change only when a human edits them and
     cuts a plugin release. There is no writer, no store, and no reader anywhere in the repo that
     connects a closed dossier to a skill's text.
  2. **The terminal outcome is not recorded as experience.** `db.close_dossier`
     (`agent_monitoring/db_sqlite.py:1694`) flips `status`/`closed_at` and nothing else;
     `resolve_approval_decision` (`agent_monitoring/api/_helpers.py:~3350`) records the verb on the
     approval row and, for `recycle`, calls `_regenerate_recycled_packet` (`:3410`) — **which
     overwrites the packet that was refused**. The state a recycle was refused *in* is destroyed by the
     regeneration that follows it.
  3. **There is no hosted wiki of any kind.** [future-activities.md](../../../../vision/future-activities.md)
     §B2 records the page list for the hosted product how-to as *still open*; ADR 0112 §6 closes it and
     this spec builds it.
- **What is emphatically NOT absent, and must not be rebuilt:**
  - **The raw digest layer exists.** ADR 0049 already binds a `session` 1:1 to a dossier, writes its
    digest **at dossier close** in two stages (deterministic then input-gated LLM), gates Stage 2 on
    `sessions.input_digest`, and materializes it through the docs bridge.
    `agent_core/agents/session_digest.py` is built and tested. **This spec extends it; it does not
    build a second digest** (VD2).
  - **The decision verbs exist.** `approvals.decision` / `approvals.conditions`
    ([migration 0045](../../../../../agent_monitoring/migrations/versions/0045_approval_decision.py)),
    `LEGAL_DECISIONS`, `_REASON_REQUIRED_DECISIONS` — all built by D12. **No verb is added or changed.**
  - **The work-type taxonomy exists.** `dossiers.work_kind`
    ([migration 0047](../../../../../agent_monitoring/migrations/versions/0047_dossier_work_request.py)).
    **No second taxonomy** (VD4).
  - **The run→work-request join exists.** `runs.dossier_id` / `runs.packet_id`
    ([migration 0048](../../../../../agent_monitoring/migrations/versions/0048_run_provenance.py)).
  - **The hosted-document-materialized-into-the-tree pattern exists.** ADR 0096, built:
    `agent_core/agents/onboarding.py::resolve_repo_profile_dir`, used from
    `agent_core/cli/native.py:80–82`. `tasks/04` reuses it (VD11).
  - **The bounded class-C pass shape exists.** `agent_core/packet_shape_review.py` (ADR 0083).
    `tasks/03` is that shape again (VD7).
- **Read before writing anything:**
  [ADR 0112](../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
  in full; [ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
  §3 (the two-stage, input-gated, fail-open shape this reuses);
  [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  (why nothing here is signed);
  [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §1 (the verb table); [ADR 0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
  (the materialization contract); the 2026-09-04 and 2026-09-08 entries of
  [status/agent-context.md](../../../../status/agent-context.md) (the three-pile split, and the
  measured AGENTS.md evidence that forbids per-agent duplication); this spec's **Review Notes**; the
  task file for the step you are on; and the last two entries of
  [status/direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline at close-out of Mode A:** `uv run pytest` — **653 passed, 12 skipped** (2026-09-08,
  spec phase-d/26). If yours differs, say so before starting.

### Task map, in dependency order

**Four task files grouped into three sessions. The group is the session unit** — do not silently take
more than the group, and do not split one without saying so.

| Session | Task files | Migration | Why these together, or alone |
|---|---|---|---|
| **A** | [`01`](tasks/01-the-experience-entry.md) — a terminal close, a `kill` and every `recycle` write one `experience_entries` row; store functions in both backends; nothing reads them yet | **one** (`0049`) | **Alone, because of the migration.** Grouping it with `02` would put two migrations in one sitting, which is the rule `CLAUDE.md` §2 exists to prevent — the second always ships unverified |
| **B** | [`02`](tasks/02-the-product-wiki.md) — `wiki_pages`, product-scoped; pages 1–5 seeded authored, page 6 reserved for the compile; the nine `SKILL.md` seeded as `agent:<key>` scope; read routes + an admin-gated PUT for the five authored pages | **one** (`0050`) | **Alone, for the same reason.** It is also where `AUTHORED_PAGE_KEYS` — the structural guard the whole compile depends on — is built and proved raising, before anything can write against it |
| **C** | [`03`](tasks/03-the-compile-pass.md) — `agent_core/skill_compiler.py`, the bounded input-gated class-C pass that writes page 6 and the per-agent skills, enqueued at terminal close only · **+** [`04`](tasks/04-runtime-materialization.md) — the runtime fetches those skills and materializes them, the nine shipped files become the fallback, plugin version decouples from skill content | **none** | **Together, because `03` alone is inert:** it compiles skills that nothing ever loads. Same stranding argument [phase-d/26](../26-ui-review-and-security-compliance-gates/spec-plan.md) used for its own group B. Neither carries a migration, so grouping them breaks no rule |

**Two conditions bind session C, and they are what keep a group from becoming a spec-sized dump:**
**`tasks/04` may not start until all twelve of `tasks/03`'s Evaluation Criteria are verified** with
real signals — as they are finished, not at the end in one pass; and **no migration is written in that
session at all.** A session C that reaches `tasks/04` with `tasks/03`'s fail-open and no-op-gate
criteria unchecked has already failed, whatever the suite says.

**`01` and `02` are each independently valuable and each leaves the tree green.** `04` carries the
spec's only packaging consequence and is deliberately last.

---

## Verified Decisions

Closed 2026-09-10 (Mode A, docs lane, stream `agent-context`). **A task file states these; it never
re-opens one.** D-1 … D-8 were settled by the user before the session; VD9 … VD12 were closed in it.

| # | Decision |
|---|---|
| **VD1** | **One digest per product, not per agent** (D-1). Evidence is cross-agent by nature — a rejection during a Code Correction run is a fact about Feature Planning too. Per-agent pools would record that fact twice and let the copies disagree. `experience_entries` is scoped by `tenant_id` and nothing else; it carries **no** agent column as a partition key. |
| **VD2** | **The digest layer is ADR 0049's session digest, promoted — not a second record type, and not a seventh packet type.** The six packet types are frozen ([ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3) and phase-d/23 already refused a seventh for the work kind. `experience_entries` is the outcome half ADR 0049 never carried; the narrative half stays in `sessions`. |
| **VD3** | **One how-to wiki per product, not per agent** (D-2). Duplicating pages per agent is exactly the redundancy measured as harmful in the 2026-09-08 AGENTS.md research entry — **no significant task-success gain at >20% inference cost**, mechanism identified as redundancy. One `wiki_pages` table, `tenant_id`-scoped. |
| **VD4** | **Skills are per agent; the agent is the gate** (D-3). The skill layer is the only one of the three that enters a context window, so it is the only one worth splitting. A compiled skill is a **view** of the one product wiki, never a fork of it. **No second work-type taxonomy** is minted: the trigger fires on `dossiers.work_kind` — `feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance · other` ([ADR 0104](../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) VD4). |
| **VD5** | **The unit is a completed execution of a work type, not a closed label** (D-4). A label closing mid-execution is not the trigger. The trigger is the dossier reaching a terminal state. |
| **VD6** | **Which events feed the digest** (D-4 + Q-1, closed 2026-09-10, [ADR 0112](../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §3). Closing-gate **approve** ✅ · **`kill`** ✅ · **`recycle`** ✅ *at the moment it fires* · **`hold`** ❌ (not terminal) · abandoned/crashed ❌ (no outcome to learn from). A recycle is captured when it fires because `_regenerate_recycled_packet` (`agent_monitoring/api/_helpers.py:3410`) **destroys the state it was refused in** — reading it back at close time is not equivalent. **A recycle entry is not a compile trigger** (VD8). |
| **VD7** | **The compile is a bounded input-gated class-C pass, not an agent** (Q-4). It is [ADR 0083](../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)/[0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)'s shape, built as `agent_core/packet_shape_review.py` already is. Closed enumerated input; **no database handle, no repository access, no tool loop, no fan-out**; one size-capped, timed-out `LLMClient` call; class C under [ADR 0069](../../../../decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md); runs in the runtime, not the hosted backend ([ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)). [ADR 0105](../../../../decisions/0105-no-refactor-cleaner-and-no-doc-updater-agent-the-functions-are-already-placed.md) already refused to make a drafting helper into an agent — **that refusal binds here.** |
| **VD8** | **Compile at terminal close only** (D-8). Never per agent step, never on a timer, never on queue depth. Gated on an `input_digest` exactly as ADR 0049 §3 gates Stage 2, so a compile over unchanged inputs is a no-op costing nothing. |
| **VD9** | **The wiki is six page kinds: five authored, one compiled** (Q-5, closed 2026-09-10). Pages 1–5 — *who must sign* · *Always/Ask/Never that apply everywhere* · *how a feature opens and closes* · *recurring skills that apply everywhere* · *where the brain lives (a pointer, never a copy)*. Page 6 — *what executing `<kind>` work has taught us*, **one per work kind actually observed**; a kind never seen has no page. **The compile writes page 6 and only page 6**, enforced structurally: pages 1–5 are not given to it as a write target. A model may not rewrite the prose stating who signs and what is forbidden. |
| **VD10** | **A compiled skill is unsigned, `observed`, and never a gate** (D-5, [ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)). Never stale, no signature, **no approval anywhere blocks on one**, the compile never touches a persona's decision queue, and **no signature column is added by this spec**. The nine shipped `SKILL.md` are the **seed and are overwritable by the compile** (D-7) — a starting point, not a protected floor. **VyomGrid's periodic review of the skill layer is out of scope and is not modelled** (D-6). |
| **VD11** | **Compiled skills are hosted rows materialized into the working tree, never committed** (Q-6, closed 2026-09-10, [ADR 0096](../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)'s shape reused verbatim). The nine `SKILL.md` remain in the plugin as the **offline and first-run fallback**. **`claude_plugin` version stops tracking skill content** — learning never requires a marketplace release, and per-tenant learning becomes possible at all. Rejected: shipping compiled skills (every compile becomes a publish; one text for every org), and injecting compiled text as run context (a context blob is the placement the AGENTS.md evidence says does not pay). |
| **VD12** | **Storage is hosted and product-scoped, `org_id ≡ tenant_id`** (Q-3, [ADR 0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)). There is no third scope — not per repo, not per agent-installation. Two new tables, two migrations, in two different sessions. |

**Nothing in this spec applies WikiSkill to the brain, the code graph, or repo-level `AGENTS.md`.**
Each was ruled out for a specific recorded reason ([ADR 0112](../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
§Context). A task that finds itself editing those is off-spec.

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
