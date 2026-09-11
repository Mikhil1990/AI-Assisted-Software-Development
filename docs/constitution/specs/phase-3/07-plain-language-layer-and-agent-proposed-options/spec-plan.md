# Spec Plan: The plain-language layer and agent-proposed options

**Phase:** 3 — Production Diagnostics & Remediation (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** A7 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** nothing unbuilt. It extends D10's packets ([ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md), built 2026-09-06),
D12's verbs ([ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md), built 2026-09-06),
D16's `planning_question` gate ([ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md), built 2026-09-08)
and S7's renderers ([ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md), built 2026-09-11).
**Governing ADR:** [0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md). **Read it in full before writing anything — §2 and §4 are where a task will look like it may take a wider, more generous branch and may not.**
**Status:** `built` · 2026-09-12 · unit A7 · [ADR 0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md), VD1–VD12. Session A (`tasks/01`+`02`) and session B (`tasks/03`+`04`) both complete, 2026-09-12, stream `agent-context`. `feature_spec`/`deployment_view` carry an optional `plain_summary` (+ `feature_spec`'s `alternatives_considered`); a `planning_question` may carry answer options; the SPA leads with the summary everywhere these artifacts render, offers alternatives as one-click recycle-reason fills, and offers options as one-click answer-box fills — one layout for every viewer, no toggle. Test count unchanged throughout (**653 passed, 12 skipped**) — no Python touched by `tasks/04`. No migration, no new route, no new packet type, no new agent, no new LLM call anywhere in this spec.

---

## Start here

- **What this delivers, in one sentence:** the artifacts personas sign carry a plain-language summary
  written by the agent that produced them, in the same call, signed with the artifact — and the two
  places where an agent's options actually inform a human (a question it is asking, and the
  alternatives it rejected) reach the card.
- **What is genuinely absent today, verified 2026-09-12:**
  1. **No artifact carries a plain-language layer.** `feature_spec`'s payload is
     `{summary, acceptance_criteria, spec_markdown}` where `summary` is the **first line of the
     request** (`agent_core/cli/plan_build.py:116`) and `acceptance_criteria` is **always `[]`**
     (`plan_build.py:420`). The only model-written field is `spec_markdown`.
  2. **`deployment_view` throws its prose away.** `_cmd_infra_audit_inventory` runs the Infrastructure
     narration (`agent_core/cli/infra.py:96`), stores it on `audit_reports.narrative`, and builds the
     packet payload from the deterministic inventory alone (`infra.py:143`).
  3. **A `planning_question` offers no answer options.** `FeaturePlanResult.questions` entries are
     `{question, persona}` (`agent_core/agents/feature_planning.py:131`), and the SPA renders one
     empty text box per question.
  4. **A reviewer recycling a `feature_spec` types a reason from scratch.** The agent's rejected
     alternatives are not emitted at all, so there is nothing to offer.
- **What is emphatically NOT absent, and must not be rebuilt:**
  - **The renderers exist** (S7, built 2026-09-11): `components/PacketContents.tsx` with its
    per-type `FIELD_MAP`, `Markdown`, `UnifiedDiff`, `Disclosure`. This unit **orders and extends**
    that map; it does not write a second renderer.
  - **The Infrastructure narration exists and is correct.** Task `02` attaches it. **Its prompt is not
    edited** (ADR 0114 §2).
  - **The `planning_question` payload, the `answers` array and the 422 exist** (D16). Options are an
    additive key on `questions[]`; the resolve contract does not change.
  - **The recycle path exists** (D12): `_recycle_action`/`_recycle_argv` are already stashed on every
    `feature_spec`/`deployment_view` packet, so a regenerated packet re-runs the same producer and
    carries the new fields for free.
  - **`DecisionActions` owns the reason box.** Task `04` gives it suggestions to fill; it does not
    move or duplicate the control.
- **Read before writing anything:** [ADR 0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  in full; [ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  §1–§4; [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §1/§3; [ADR 0108](../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  §1/§3/§9; [ADR 0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
  §2; [ADR 0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
  (what belongs in `SHARED_RULES` and what does not); this spec's **Review Notes**; the task file for
  the step you are on; and the last two entries of
  [status/direction-wedge.md](../../../../status/direction-wedge.md).
- **Four task files, grouped into two sessions** ([CLAUDE.md §2](../../../../../CLAUDE.md) permits a
  spec to group its task files, and this spec does). **The group is the session unit — do not take
  more than the group:**

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **A** | `01` + `02` | none | Both put a `plain_summary` on a packet, and `02` is small (attach prose that already exists). Doing them together settles one field name and one absent-value convention across both types. **`01`'s Evaluation Criteria are verified in full before `02` starts** |
  | **B** | `03` + `04` | none | `03` is the last producer-side change; `04` renders everything the three producer tasks emit. Rendering before the payloads exist invites a card built against a guess |

- **No migration, no new route, no new packet type, no new agent and no new LLM call anywhere in this
  spec.** Everything rides `packets.payload_json` and `approvals.patch_data`. **If you reach for
  `alembic revision`, a new FastAPI route, a seventh `PACKET_TYPES` entry or a second model call in
  any task here, stop and report it** — ADR 0114's Consequences say such a task has found a gap in
  the ADR's premise.
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before your
  first edit. S7 closed at **653 passed, 12 skipped** (2026-09-11). If yours differs, say so before
  starting rather than absorbing it. (A single order-dependent failure in
  `tests/agent_monitoring/test_cloud_grants.py` was seen on 2026-09-08 and passes in isolation; it is
  not this spec's.)
- **Out of scope, named so a task does not drift into it:**
  - **`test_plan`.** It carries no plain-language field (ADR 0114 §2) — there is no LLM call behind
    it, and adding one is the separate summarization pass ADR 0113 §7 forbids. **Do not extend
    `_derive_test_cases_from_patch`, and do not add a call to `cmd_build`.**
  - **`ChangeProposal` / the `cloud_change` card's proposal shape** — unit **R18**.
  - **Baseline sections and the `BaselineDeriver`** (ADR 0114 §5). No prompt under
    `agent_core/prompts/baseline/` is touched, and `prompt_version` does not move.
  - **The Infrastructure prompt** (`agent_core/agents/infrastructure.py`). Task `02` reads the
    narration it already produces.
  - **Any per-viewer or per-persona layout control, preference or stored choice** (ADR 0114 §3,
    ADR 0113 §4). No `localStorage`, no toggle.
  - **Preselecting an agent's recommended answer**, or relaxing ADR 0108 §3's 422 (VD9).
  - **A seventh packet type or any change to `verify_packet_wiring()`** (ADR 0099 §3).
  - **The native `feature-planning` path.** It creates no packet (ADR 0114 §6); `SKILL.md` is
    regenerated only if `SHARED_RULES` changes, which in this spec it does not (Review Note 6).

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-feature-spec-carries-a-plain-summary-and-its-rejected-alternatives.md) — Feature Planning's Format B gains a plain-language summary and an alternatives section; both land on the `feature_spec` packet payload, the `feature_spec_build` approval payload, and `PACKET_TYPES.optional_fields` | none |
| [`02`](tasks/02-the-deployment-view-carries-the-narration-summary.md) — `_cmd_infra_audit_inventory` attaches the narration's `## Summary` to the `deployment_view` payload; absent when the fail-open narration produced none | none |
| [`03`](tasks/03-a-clarifying-question-may-offer-answer-options.md) — Feature Planning's Format A may offer answer options with at most one marked recommended; they ride `patch_data.questions[].options` | none |
| [`04`](tasks/04-one-layout-for-everyone-and-one-click-recycle-reasons.md) — the summary leads on every surface that shows these artifacts, alternatives become one-click recycle reasons, options become fill-the-answer controls, absence is stated; docs reconciled | none |

---

## Decisions Required Before Implementation

**All closed 2026-09-12 in the Mode A session; none remain.** Each row is struck and restated in
*Verified Decisions* below or in [ADR 0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md).

| # | Decision | Closed by |
|---|---|---|
| ~~D1~~ | ~~Which artifacts get the plain-language layer first~~ | ADR 0114 §2; VD1, VD2, VD3 |
| ~~D2~~ | ~~Field or wrapper, and is the summary signed with the payload~~ | ADR 0114 §1; VD4, VD5 |
| ~~D3~~ | ~~A per-viewer control or one layout for everyone~~ | ADR 0114 §3; VD6, VD7 |
| ~~D4~~ | ~~Options: the broad reading, the narrow one, or neither~~ | ADR 0114 §4; VD8, VD9, VD10 |
| ~~D5~~ | ~~Whether ADR 0048's baseline deriver is the home for section summaries~~ | ADR 0114 §5; VD11 |

---

## Verified Decisions

All closed 2026-09-12 with the user, in session. **A task file states these; it never re-opens one as
a fork.**

| # | Decision |
|---|---|
| **VD1** | **`feature_spec` gets the plain-language summary from Feature Planning's own call**, as a new Format B heading. It is the one recyclable type whose payload already has a model-written field. |
| **VD2** | **`deployment_view` gets it from the narration that already runs** (`infra.py:96`), attached to the payload. **No new call and no prompt change** to the Infrastructure agent. The narration is fail-open, so the field is genuinely optional and its absence is shown, not hidden (VD7). |
| **VD3** | **`test_plan` carries no plain-language field.** `_derive_test_cases_from_patch` is a regex over the diff; there is no call to extend, and adding one is ADR 0113 §7's forbidden separate pass. A later unit that wants it changes ADR 0114 — most likely via Feature Build's own class-E call. |
| **VD4** | **The summary is an optional `payload_json` field, never a wrapper.** The ADR 0099 §1 envelope is frozen; `spec_markdown` is the precedent for a payload key beyond the declared shape. The field name is **`plain_summary`** on both types, and `feature_spec` additionally carries **`alternatives_considered`**. Both are added to that type's `PACKET_TYPES.optional_fields`. |
| **VD5** | **The summary is signed with the payload, and that is the point.** A signature attaches to the packet row, so a payload field is signed by construction: **the signer attests the plain text faithfully represents the detail.** An unsigned paraphrase would need a column outside `payload_json` — the envelope change VD4 refuses — and would put the sentence people actually read outside the signature. |
| **VD6** | **One layout for every viewer: summary first, full detail beneath it uncollapsed, raw payload behind S7's existing disclosure.** No toggle, no preference, no stored layout — not per persona (already forbidden by ADR 0113 §4) and not per individual (which §4 left to this unit). A control may not hide the detail (ADR 0113 §1), so it could only reorder; and a per-viewer layout makes "what did the signer see" unanswerable from the record. |
| **VD7** | **An absent summary is stated plainly on the card**, with the verbs left usable — ADR 0113 §1's fail-open rendering rule. A card that silently renders nothing where the summary would be is the defect. |
| **VD8** | **No agent ever recommends approval of its own artifact.** Options exist in exactly two places: answer options on a question the agent is asking (VD9), and the alternatives a producer rejected while choosing (VD10). Both the broad reading ("every artifact carries the agent's recommended option") and the narrow one ("options only on recycle") are rejected. |
| **VD9** | **A `planning_question` may carry answer options, at most one marked recommended, and never preselected.** The answer box starts empty and ADR 0108 §3's 422 on approving with no answers is unchanged in strictness. Options are additive on `patch_data.questions[]`; `recycle` stays refused (ADR 0108 §9). |
| **VD10** | **Feature Planning emits the alternatives it seriously considered and rejected, with why not**, in the same call; each is offered on the card as a control that **fills the recycle reason box and never submits it** (ADR 0102: a recycle costs a model call and stays a deliberate verb). `feature_spec` only — a `deployment_view` is an inventory and chose nothing. |
| **VD11** | **Baseline sections get no summary layer, and the `BaselineDeriver` is not the home for one.** A prompt change bumps `prompt_version` → every section's `input_digest` moves → every section re-drafts → run-to-run variation bumps `version` → D3 marks every ratified signature stale at once. That is exactly the churn ADR 0047 §2 and ADR 0048 §2's input gate exist to prevent; storing it outside the hashed `text` would leave it unsigned, against VD5. |
| **VD12** | **The native path is out of scope.** The native `feature-planning` skill writes `spec.md`/`task.md` and creates no packet; `feature_spec` packets come only from headless `plan` / `level-2` (`_run_feature_planning`, shared by both). The new headings are output mechanics, which ADR 0106 §4 keeps **out** of `SHARED_RULES` — so `SKILL.md` is not regenerated by this spec. |

---

## Review Notes

**Read these now, not at review time.** Each is a regression that passes a naive reading of the
success criteria.

1. **The prompt edit will silently eat the spec.** `SPEC_RE` captures everything from `## Spec Plan`
   up to `## Task File`, and `TASK_RE` captures to the end of the output. **A new heading placed
   between them lands inside `spec_plan` or `task_file`.** Put the new headings **before**
   `## Spec Plan`, and verify that a model response carrying none of them still yields
   byte-identical `spec_plan` and `task_file` — that is criterion 1 of task `01`, not a footnote.
2. **The question parser will read an option as a question.** `_parse_plan_output` strips each line
   and treats **any** line starting with `-` as a new question. An indented `- option` sub-bullet
   therefore becomes a fourth question routed to a persona. Options must use a marker the existing
   loop ignores, and a pre-change response must parse to exactly the same questions (task `03`).
3. **`plain_summary` must not quietly replace `summary`.** `feature_spec.summary` is a **required**
   field, is also carried on the `feature_spec_build` approval as `request_summary`, and feeds the
   Inbox card's lead line. Changing its source changes an existing contract for a field this spec was
   not asked to touch. Add a field; leave `summary` alone.
4. **A recycled packet must carry the new fields too.** Recycle re-runs the producer through the same
   `_run_feature_planning` / `infra-audit` path, so this is free — but it is exactly the thing that
   breaks if a task writes the new fields at a call site *outside* those helpers. Verify on a
   superseding packet, not only a first one.
5. **The absent case is the common case for `deployment_view`.** The narration is skipped with no
   credentials and swallowed on failure (`infra.py:99`). A task that verifies only the happy path has
   verified the rarer one. Both must be shown: field present with prose, and field absent with the
   card saying so (VD7).
6. **Agent rule text is generated, never hand-written into a `SKILL.md`** (ADR 0106). These changes
   are output *mechanics* and belong in `DEFAULT_SYSTEM_PROMPT`, **not** `SHARED_RULES` (ADR 0106
   §4, VD12). Either way `uv run python scripts/render_agent_rules.py --check` must exit 0 — if you
   find yourself running `--write`, you have put format mechanics in the shared block.
7. **A signed field is a real obligation, not a label.** VD5 makes the signer accountable for the
   summary. Nothing may auto-check, score or gate on it (ADR 0114 §6), and the card must never imply
   the summary is "just" a convenience — the raw payload stays one click away, and the detail stays
   on screen.
8. **The recommended option must never arrive preselected** (VD9). The failure it prevents is a
   reviewer clicking approve on a question gate without composing an answer — ADR 0108 §3's 422 made
   literal-but-meaningless. Verify that the answer box is empty on first render even when an option
   is marked recommended, and that `approveBlocked` still holds.
9. **One-click reasons fill, never submit.** A recycle costs a model call and supersedes the packet
   (ADR 0102). A control that submits on click makes the cheapest, most expensive action in the
   system a single misclick.
10. **`PACKET_TYPES` edits are publishing edits.** `optional_fields` is what a customer producing the
    document themselves is shown and what `packet_shape_review` reviews an upload against. Adding an
    optional field is safe; making either new field **required**, or touching the six types or
    `verify_packet_wiring()`, is not (ADR 0099 §3).
