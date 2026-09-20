# Spec Plan: `agent-cli correct` is retired — the skill plus the patch-approval flow is the only safeguard path

**Status:** `built` · 2026-09-20 · unit G10 · tests 689 · no migration; tasks/01 → 02 in one session — `agent-cli correct`, `CodeCorrectionAgent` and the `code_correction_pr` gate retired; governing ADR [0180](../../../../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** gap **G10** — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps still open* · **Stream:** `agent-context`
**Depends on:** phase-d/30 `tasks/03` (ADR 0153 §4 — `_approve_patch_approval` no longer chains a `code_correction_pr`; `cmd_correct` is the type's only producer) — built.
**Governing ADR:** [0180](../../../../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md)
(read in full before any task — its reference sweep is this spec's worklist). Also binding:
[0001](../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md),
[0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md),
[0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md),
[0106](../../../../decisions/0106-an-agents-behavioural-rules-are-authored-once-in-the-agent-module-and-rendered-into-every-execution-path-a-skill-file-may-not-author-agent-behaviour.md) (as narrowed, §1 code-correction only),
[0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md),
[0152](../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md),
[0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md).

---

## Why this spec exists

`agent-cli correct` is a live, undocumented bypass of the governed safeguard-patch path: one command
runs the four-agent LLM loop, pushes a **non-draft PR** and creates a legacy `code_correction_pr`
merge gate with no packet admission, no patch-approval gate (opt-in only) and no `fix_ready` flow.
ADR 0180 retired it; this spec is the build order — delete the command and its approval surface,
keep the authored rule source the governed skill renders from, and reconcile every doc that
described the retired path.

## Start here

| Session | Task | What it does |
|---|---|---|
| A | [tasks/01](tasks/01-delete-the-correct-command-and-its-approval-surface.md) | **Code deletion, one sitting.** `cmd_correct`, its subparser/wiring/export, the `CodeCorrectionAgent` class, `_patch_approval_sink`, the `code_correction_pr` notification template and persona-map row, and the tests that exercise them; `SHARED_RULES`, `apply_and_propose_patch` and the history-rendering `correct` branch stay. Suite green; every grep in the task's criteria at its expected count. |
| B | [tasks/02](tasks/02-docs-map-and-plugin-reconcile.md) | **Docs reconcile.** map/01·03·04·05 rows, architecture 05/06/08 + blocks/code-correction.md, the three product docs, the plugin SKILL.md/README prose, workflow 02 row 11's retire note; render check and plugin validation stay green; **the full-suite test run — once, at the end of Mode B, after all tasks are over (owner's instruction)**; closes the spec. |

One session, two task files: tasks/01's Evaluation Criteria are verified in full before tasks/02
starts (tasks/02 reconciles docs to the code tasks/01 leaves behind). No task may add a migration,
a test, or a dependency.

## Decisions Required Before Implementation

| # | Decision | State |
|---|---|---|
| D1 | Retire or retain `agent-cli correct`? | ~~**Closed 2026-09-20** — ADR 0180: **retire** (option a). There is an explicit recorded keep-decision (ADR 0106 §1, 2026-09-07: "both execution models stay", subprocess-path retirement explicitly rejected); it is honored by recording it and narrowly superseded — its rationale (unattended execution for CI/queue/webhooks) was removed for code-writing agents by ADR 0149 §2, and unlike the retained `build` there is no admission seam: `cmd_build` fails closed on a signed `feature_spec` packet, `cmd_correct` requires nothing and opens a non-draft PR by default. Owner confirmed retire in-session.~~ |
| D2 | If retiring: what breaks? (the reference sweep) | ~~**Closed 2026-09-20** — ADR 0180 §Reference sweep: the complete enumerate, verified against code — module, subparser, export, enqueue help text, agent class, sink, notification row, persona-map row, tests, every map/architecture/product/plugin mention; with the keeps named (`SHARED_RULES`, `apply_and_propose_patch`, the `derive_pipeline_stages` history branch, migration 0007, ledgers, archive). The map edit is mandatory (a surface/agent edge changes).~~ |
| D3 | If retaining: the minimum governance seam? | ~~**Closed 2026-09-20 — not taken.** The seam was decided concretely (must never open a non-draft PR; must require an admitted packet, mirroring `cmd_build`'s fail-closed check) and is recorded in ADR 0180 §Rejected as the not-taken alternative, so a future retain-proposal starts from it.~~ |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | **The command and its wiring go; nothing replaces them.** `agent_core/cli/correct.py` is deleted; `_main.py` loses the import, the `correct` subparser (and its eleven flags) and the `correct` example in `cmd_enqueue`'s help; `agent_core/cli/__init__.py` loses the `cmd_correct` export. `agent-cli --help` no longer lists `correct`; `agent-cli correct` exits 2 (argparse's invalid-choice error). |
| **VD2** | **The authored rule source stays; the dead execution path goes.** `agent_core/agents/code_correction.py` keeps `SHARED_RULES` (the ADR 0106 §2 authored source), its `DEFAULT_SYSTEM_PROMPT` composition and `apply_and_propose_patch` (`agent-cli apply-patch` uses it); the `CodeCorrectionAgent` class — the module's only other content — is deleted with its sole caller. `scripts/render_agent_rules.py --check` stays green throughout: the governed skill's generated rules block is rendered from the module that stays. |
| **VD3** | **`code_correction_pr` is never produced or advertised again.** The template row leaves `notifications.py`; the type leaves `GATE_OWNER_PERSONA`; the `_approve_patch_approval` docstring and the bare-`pr_url` comment are reworded. The bare-`pr_url` fallthrough itself is untouched (`feature_build_pr` still flows through it). No shim for legacy pending rows: an org admin resolves them once via the existing admin-substitute path (ADR 0180 §Decision 3). |
| **VD4** | **History is inert, not rewritten.** `derive_pipeline_stages` keeps its `action == "correct"` branch — existing `correct` runs, their JSONL records and snapshots keep rendering in `/runs` and the SPA. Migration `0007`'s comment, `docs/status/*` entries, `docs/archive/` and `docs/decisions/*` (including ADR 0180) keep their mentions. `build/lib/` is stale generated output outside every grep scope. |
| **VD5** | **Tests shrink with the surface; nothing is added.** The two `test_cmd_correct_*` tests are deleted with the command they exercise; `code_correction_pr` fixtures in `test_db.py` / `test_api.py` / `test_notifications.py` migrate to `feature_build_pr` (same owner persona, same bare-`pr_url` shape) so the coverage they carry — approval CRUD, owner checks, no-merge fallthrough — survives. K7 holds: no new test file, no new test. |
| **VD6** | **The docs reconcile set moves with the build, in `tasks/02`:** map/05's `correct` row, map/01's Code Correction rows, map/03's R2 flow and gate rows, map/04's vestigial-field notes, architecture 05/06/08 + `blocks/code-correction.md`, the three `docs/product/*` pages, the plugin SKILL.md/README prose (body only — the frontmatter `description` is not edited, K5), and workflow 02 row 11's explicit retire note. Status ledgers get dated entries, never rewrites (N12). |
| **VD7** | **The full pytest run happens once, at the end of Mode B after all tasks are over** (owner's instruction, as in phase-b/51): the final criterion of tasks/02, recorded before/after in the implementation log. Baseline at Mode A close: **691 passed** (CLAUDE.md §8). |

## Existing System Fit — reuse, never duplicate

- **The governed path is already built end to end** — the `code-correction` skill, `agent-cli
  context`, the skill's own `code_correction_patch` submit, `_approve_patch_approval`'s
  `ready_for_developer`, ready-work's `fix_ready`, `agent-cli apply-patch`. This spec deletes a
  bypass; it builds no replacement.
- **`scripts/render_agent_rules.py`** already enforces the authored-source invariant (ADR 0106 §3);
  its `--check` mode is the signal that VD2 held.
- **The admin-substitute approval path** (`_require_gate_owner`'s fallback chain) already resolves a
  legacy pending gate; no shim is added (ADR 0180 §Decision 3).

## Review Notes — the regressions a naive reading passes

1. **Do not delete `agent_core/agents/code_correction.py` wholesale.** The module holds three things:
   the dead class, the authored rules, and the governed path's apply machinery. Deleting the file
   orphans the skill's rendered rules block (`render_agent_rules.py --check` fails) and breaks
   `agent-cli apply-patch` (`apply_and_propose_patch` lives there). Only the class goes (VD2).
2. **Do not "tidy" `derive_pipeline_stages`' `correct` branch in the same sweep.** Existing run rows
   with `action='correct'` are real history; removing the branch blanks their stage rendering in
   `/runs`. The branch is a named residual (VD4), not dead code.
3. **The test-fixture migration must preserve what the fixtures tested.** Swapping
   `code_correction_pr` → `feature_build_pr` changes nothing about owner persona (`tech_lead`) or
   the bare-`pr_url` fallthrough; a swap to a *persona-less* type would silently un-test the
   ADR 0151 owner checks those fixtures exist for.
4. **Deleting the persona-map row must not strand the admin path.** `_require_gate_owner`'s
   fallback (dossier claim → org slot → admin) is what resolves a legacy pending row after the row
   is gone; a naive edit that raises on an unknown type instead of falling through would 500 the
   approve route for that legacy row. The task's criterion exercises the fallback, not just the grep.
5. **The SKILL.md edits are body prose only.** The frontmatter `description` is the auto-trigger
   contract (K5) and is not touched; the three prose references to the subprocess twin are corrected
   to the governed flow, and `claude plugin validate --strict` must stay green.
6. **Greps are run against the working tree, not `build/`.** The stale `build/lib/` copies keep old
   strings; no grep scope includes them, and re-generating `build/` is out of scope.
7. **No test-writing.** K7 holds — the suite runs, nothing new is added; any new test in a task is a
   defect in that task. The full suite runs **once**, at the end of tasks/02, after all tasks are
   over (owner's instruction).

## Data Changes

None. No migration; historical `approvals`/`runs` rows are read as they always were. A legacy
pending `code_correction_pr` row, if any exists in a live DB, is resolved by a person through the
existing API — no data change ships with this spec.

## API Contract

No route changes. `POST /api/approvals/{id}/decision` keeps the bare-`pr_url` fallthrough (for
`feature_build_pr`); the retired type's owner row is gone (VD3). No new route family (K3), no new
approval type, no new verb.
