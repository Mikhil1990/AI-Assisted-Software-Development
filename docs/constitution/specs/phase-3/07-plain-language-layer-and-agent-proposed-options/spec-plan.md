# Spec Plan: The plain-language layer and agent-proposed options

**Unit:** A7 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-12 · unit A7 · [ADR 0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md), VD1–VD12. Session A (`tasks/01`+`02`) and session B (`tasks/03`+`04`) both complete, 2026-09-12, stream `agent-context`. `feature_spec`/`deployment_view` carry an optional `plain_summary` (+ `feature_spec`'s `alternatives_considered`); a `planning_question` may carry answer options; the SPA leads with the summary everywhere these artifacts render, offers alternatives as one-click recycle-reason fills, and offers options as one-click answer-box fills — one layout for every viewer, no toggle. Test count unchanged throughout (**653 passed, 12 skipped**) — no Python touched by `tasks/04`. No migration, no new route, no new packet type, no new agent, no new LLM call anywhere in this spec.

---

## Start here

This spec adds a plain‑language summary to `feature_spec` (from the planning call) and to `deployment_view` (from the existing infrastructure narration), both signed with the packet. It introduces answer options on `planning_question` approvals and presents rejected alternatives as one‑click recycle reasons on `feature_spec`. All viewers see the same layout: summary first, full detail uncollapsed, raw payload behind a disclosure. No new packet types, routes, migrations, or LLM calls are introduced – the changes reuse existing calls and fields.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **A** | `01` + `02` | none | Both put a `plain_summary` on a packet, and `02` is small (attach prose that already exists). Doing them together settles one field name and one absent-value convention across both types. **`01`'s Evaluation Criteria are verified in full before `02` starts** |
  | **B** | `03` + `04` | none | `03` is the last producer-side change; `04` renders everything the three producer tasks emit. Rendering before the payloads exist invites a card built against a guess |
| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-feature-spec-carries-a-plain-summary-and-its-rejected-alternatives.md) — Feature Planning's Format B gains a plain-language summary and an alternatives section; both land on the `feature_spec` packet payload, the `feature_spec_build` approval payload, and `PACKET_TYPES.optional_fields` | none |
| [`02`](tasks/02-the-deployment-view-carries-the-narration-summary.md) — `_cmd_infra_audit_inventory` attaches the narration's `## Summary` to the `deployment_view` payload; absent when the fail-open narration produced none | none |
| [`03`](tasks/03-a-clarifying-question-may-offer-answer-options.md) — Feature Planning's Format A may offer answer options with at most one marked recommended; they ride `patch_data.questions[].options` | none |
| [`04`](tasks/04-one-layout-for-everyone-and-one-click-recycle-reasons.md) — the summary leads on every surface that shows these artifacts, alternatives become one-click recycle reasons, options become fill-the-answer controls, absence is stated; docs reconciled | none |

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

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
