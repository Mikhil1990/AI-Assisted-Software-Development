# 0180. `agent-cli correct` is retired: the code-correction skill plus the `code_correction_patch` flow is the only safeguard-patch path

**Status:** Accepted (decision recorded; nothing built — spec [phase-b/52](../constitution/specs/phase-b/52-retire-agent-cli-correct/spec-plan.md))
**Date:** 2026-09-20
**Supersedes:** [ADR 0106](0106-an-agents-behavioural-rules-are-authored-once-in-the-agent-module-and-rendered-into-every-execution-path-a-skill-file-may-not-author-agent-behaviour.md) §1 **as applied to code correction only** — the "both execution models stay" decision for the code-correction loop. ADR 0106 §1–§6 otherwise stand, including for `impact`/`plan`/`build`, whose subprocess paths keep legitimate unattended **non-code** uses.
**Upholds:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §2 (the app never queues `build` or `correct`; our servers have no code-generation runtime), [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §5 (the Tech Lead's own Claude Code applies a ready patch), [ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) §4 (servers never apply, push or merge), [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) (admission fails closed), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §4 as narrowed by [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) (Claude Code submits; humans decide in the app).
**Raised by:** the agent-context stream's Mode A session of 2026-09-20, which verified the earlier implementation is still live in code.

## Context

The governed safeguard-patch path (ADR 0153 §4, ADR 0152 §5): a developer's Claude Code runs the
`code-correction` skill, takes context from `agent-cli context`, writes the patch itself, and
submits it as a `code_correction_patch` approval; the Tech Lead approves; approve marks it
`ready_for_developer` (`_helpers.py::_approve_patch_approval`); it appears in ready-work's
`fix_ready` list and the Tech Lead applies it on their own checkout.

**An earlier implementation is still live and is a full bypass of that path.** Verified 2026-09-20:

- `agent_core/cli/correct.py::cmd_correct` runs the whole four-agent LLM loop itself
  (Product Understanding → Incident Learning → Change Impact → Code Correction, each its own
  `LLMClient` call), calls `apply_and_propose_patch` — branch → sandbox tests → **push → non-draft
  `gh pr create`** — and creates a legacy `code_correction_pr` approval plus a notification
  (`correct.py:152–157`; template `agent_monitoring/notifications.py:30`).
- It requires **nothing**: no work request, no packet, no admission check (`require_admitted_packet`
  appears nowhere in its path); the pre-apply human look at the patch is **opt-in**
  (`--require-patch-approval`, off by default). One command goes diff → pushed non-draft PR with no
  packet admission, no patch-approval gate and no `fix_ready` flow.
- The `code_correction_pr` type still sits in `GATE_OWNER_PERSONA`
  (`agent_monitoring/api/_helpers.py:1606`) and in the bare-`pr_url` comment block (~`:4535`).
  Since phase-d/30 `tasks/03` (ADR 0153 §4), `cmd_correct` is the **only producer** of the type —
  nothing chains it after a patch approval any more.
- `cmd_enqueue`'s help text still advertises `correct` as an enqueueable action
  (`agent_core/cli/_main.py:1022`), even though ADR 0149 §2 bans queueing it hosted.
- Nothing in the workflow docs describes this path: workflow 02 names `agent-cli build` as the
  deliberately retained local path (row 11) and is silent on `correct`. It survives by history,
  not by decision.

**A decision to keep it *was* once made — and recorded.** [ADR 0106](0106-an-agents-behavioural-rules-are-authored-once-in-the-agent-module-and-rendered-into-every-execution-path-a-skill-file-may-not-author-agent-behaviour.md)
§1 (2026-09-07) decided "both execution models stay" for all four loop agents and rejected retiring
the subprocess path. That decision is honored by recording it here as the decision this ADR
supersedes. Its stated rationale — the subprocess path runs *unattended*, which "CI, the job queue
and every webhook fan-out" need — no longer exists for code-writing agents: ADR 0149 §2 (2026-09-17)
banned queueing `correct` on our servers, and ADR 0153 §4 banned servers applying patches. The
unattended constraint that justified the subprocess path is gone for exactly this agent.

**Why the `build` precedent does not transfer.** `agent-cli build` was retained (workflow 02 row 11)
*with a stated governance seam*: `cmd_build` calls `require_admitted_packet(expected_type="feature_spec")`
and fails closed (map/05) — the run is tied to a human-ratified plan before anything touches the
repo. `cmd_correct` has no seam of any kind. Same surface shape, opposite governance; retaining it
"like `build`" would mean bolting admission onto a loop whose every other affordance (non-draft PR
by default, opt-in patch approval, its own private four-agent run) duplicates the governed path
worse. The plugin skill itself states it replaced this exact behaviour
(`claude_plugin/skills/code-correction/SKILL.md:13`).

## Decision

**`agent-cli correct` is retired. The safeguard-patch path is the code-correction skill plus the
`code_correction_patch` approval flow, full stop.** No subprocess path writes safeguard code; no
`code_correction_pr` approval is ever created again.

1. **The command goes.** `agent_core/cli/correct.py` (`cmd_correct`), its subparser and argparse
   wiring in `_main.py`, the `cmd_correct` export in `agent_core/cli/__init__.py`, and the
   `correct` example in `cmd_enqueue`'s help text are deleted.
2. **The agent class goes; the authored rules stay.** `CodeCorrectionAgent` (the class and its
   execute/apply internals in `agent_core/agents/code_correction.py`) loses its only caller with
   `cmd_correct` and is deleted. **`SHARED_RULES` and the module stay** — ADR 0106 §2–§3 makes the
   agent module the single authored source of the agent's behavioural rules, and
   `scripts/render_agent_rules.py` renders the skill's generated block from
   `code_correction.py::SHARED_RULES` by AST read. The generated block does **not** survive
   independently of the module; deleting the module would orphan the governed skill's rules.
   `apply_and_propose_patch` also stays — `agent-cli apply-patch` (the governed path) uses it.
3. **The legacy approval type stops being produced and loses its affordances.** The
   `code_correction_pr` template row leaves `notifications.py`, and the type leaves
   `GATE_OWNER_PERSONA`. No compatibility shim is added for historical pending rows (pre-GA; one
   real installation): a legacy pending `code_correction_pr` row is resolved — approved or,
   honestly, rejected — by an org admin before upgrading, via the existing admin-substitute path;
   the bare-`pr_url` fallthrough itself is untouched (it still serves `feature_build_pr`).
4. **The pre-apply sink helper goes.** `_common.py::_patch_approval_sink` existed to feed
   `CodeCorrectionAgent`'s opt-in gate; its only caller is `cmd_correct`. The governed
   `code_correction_patch` approval is created by the skill's own submit step, not by this sink.
5. **Historical truth is not rewritten.** Existing `runs` rows with `action='correct'`, their JSONL
   records and context snapshots keep rendering:
   `_helpers.py::derive_pipeline_stages` keeps its `correct` branch. Migration `0007`'s mention of
   the type is history and is not touched. `docs/status/*` and `docs/archive/` mentions are
   append-only ledgers and superseded material respectively — never reconcile targets.

### Reference sweep (the complete enumerate, verified 2026-09-20)

| Surface | Reference | Fate |
|---|---|---|
| `agent_core/cli/correct.py` | the whole module (`cmd_correct`, the four-agent loop) | delete |
| `agent_core/cli/_main.py` | import (`:13`), subparser + flags (`:425–474`), `enqueue` help text (`:1022`) | delete / reword |
| `agent_core/cli/__init__.py` | `cmd_correct` export (`:54`) | delete |
| `agent_core/agents/code_correction.py` | `CodeCorrectionAgent` class (`:72` + helpers) | delete |
| `agent_core/agents/code_correction.py` | `SHARED_RULES`, `DEFAULT_SYSTEM_PROMPT`, `apply_and_propose_patch` (`:231`) | **keep** (ADR 0106 §2; `apply-patch` uses it) |
| `agent_core/cli/_common.py` | `_patch_approval_sink` (`:45`) | delete |
| `agent_monitoring/notifications.py` | `"code_correction_pr"` template row (`:30`) | delete |
| `agent_monitoring/api/_helpers.py` | `GATE_OWNER_PERSONA` row (`:1606`); `_approve_patch_approval` docstring mention (`:921`); bare-`pr_url` comment (`:4535`) | delete / reword |
| `agent_monitoring/api/_helpers.py` | `derive_pipeline_stages` `correct` branch (`:867–900`) | **keep** (historical run rendering) |
| tests | `tests/agent_core/test_cli_instrumentation.py::test_cmd_correct_*` (`:110`, `:176`) | delete (they exercise the retired command) |
| tests | `code_correction_pr` used as a fixture type in `test_db.py`, `test_api.py`, `test_notifications.py` | migrate to a surviving tech-lead bare-`pr_url` type (`feature_build_pr`) |
| map/ | `05-surface-map.md` `correct` row (`:18`); `01-feature-map.md` (`:66`, `:73`, `:157`, `:178`, `:179`); `03-runtime-flows.md` R2 (`:38–48`), (`:65`, `:68`); `04-data-contracts.md` (`:60`, `:172`) | reconciled by the spec (a surface/agent edge changes — the map edit is mandatory) |
| architecture/ | `05-building-block-view.md` (`:94`, `:133`); `06-runtime-view.md` (`:30`, `:43`); `08-crosscutting-concepts.md` (`:145`); `blocks/code-correction.md` (`:14`, `:47`, `:58`) | reconciled by the spec |
| product docs | `docs/product/approval-model.md` (`:25`, `:35`, `:53`, `:86`, `:104`); `hitl-decision-model.md` (`:29`, `:31`); `personas.md` (`:34`, `:71`, `:86`) | reconciled by the spec |
| plugin | `claude_plugin/skills/code-correction/SKILL.md` (`:13`, `:64`, `:97`, `:166–169`); `claude_plugin/README.md` (`:31`, `:39`) | reconciled by the spec (body prose only — the frontmatter `description` is not changed, K5 does not apply) |
| history (untouched) | migration `0007` comment; `docs/status/*` entries; `docs/archive/roadmap/*`; stale `build/lib/` copies | not reconciled — ledgers, history, generated artifacts |

### Expected residuals after the build (state up front, so greps cannot "fail")

- `grep -rn "cmd_correct" agent_core/` → **0**; `grep -rn "CodeCorrectionAgent" agent_core/ tests/` → **0**;
  `grep -rn '"code_correction_pr"' agent_core/ agent_monitoring/` → **0**;
  `grep -rn "_patch_approval_sink" agent_core/` → **0**.
- `grep -rn "correct" ...` broadly obviously remains non-zero: the English word, the `action='correct'`
  history branch, `--from-ticket`-era run rows, and `skipped_no_incident`-style statuses are not in scope.
- `agent_monitoring/migrations/versions/0007_*`, `docs/status/*`, `docs/archive/`, `docs/decisions/*`
  (including this ADR) and `build/lib/` keep their mentions. `build/` is stale generated output,
  outside every grep scope above.

## Consequences

- **One door for safeguard patches.** A patch reaches a repository only through the skill →
  `code_correction_patch` approval → `ready_for_developer` → Tech Lead's own Claude Code chain.
  Packet admission, the patch-approval gate and `fix_ready` are no longer bypassable by a flag-less
  one-liner, and the app's approval inbox stops advertising a merge gate that only one retired
  command ever produced.
- **The plugin surface is unchanged in shape** — the skill already describes the governed path; only
  its three prose references to the subprocess twin are corrected, and `render_agent_rules.py
  --check` must stay green throughout (SHARED_RULES untouched).
- **ADR 0106 is narrowed, not contradicted in spirit.** Its actual subject — one authored rule
  source, rendered everywhere — is *strengthened*: the module stays the authored source, and the
  only thing retired is an unattended execution path the later ADRs removed the need for.
- **Legacy data is inert, not lost.** Old `correct` runs and any resolved `code_correction_pr` rows
  keep rendering everywhere they render today; a legacy *pending* row needs an admin decision once.

## Rejected

- **Retain `cmd_correct`, documented like `build`, with a minimum governance seam** (it must require
  an admitted packet and must never open a non-draft PR). Rejected: that repairs the surface while
  keeping a second full four-agent LLM loop, a second approval producer and a second patch-writer
  whose every legitimate use is already covered by the governed skill; the owner chose retirement
  in-session (2026-09-20). The seam is recorded here as the not-taken alternative so a future
  retain-proposal starts from it, not from scratch.
- **Retain with a deprecation warning only.** A warning still leaves the bypass one flag away, and
  the bypass is the defect.
- **Keep the `code_correction_pr` type and its persona-map row for legacy rows.** A shim that keeps
  resolution affordances for a type nothing produces is exactly the survives-by-history posture this
  ADR closes; the admin-substitute path already resolves a legacy row.
- **Delete `agent_core/agents/code_correction.py` wholesale.** Orphans the governed skill's rendered
  rules (ADR 0106 §3) and breaks `agent-cli apply-patch` (`apply_and_propose_patch`), the governed
  path's own apply step.
