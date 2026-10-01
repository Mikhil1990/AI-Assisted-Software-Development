# 0243. A spec's own open decisions are asked through the one question channel, and hold its sign

**Status:** Accepted — code built 2026-10-01, owner demo pending
**Date:** 2026-10-01
**Unit:** **U19** ([unit-catalog.md](../roadmap/unit-catalog.md)) · stream `agent-context`
**Request:** [01-open-dossier](../constitution/requests/01-open-dossier/request.md) — statement #27
**Scopes:** spec [phase-b/69](../constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md)
**Amends:** [ADR 0206](0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md)
— extends its one question channel from the brief's `decisions_needed` to the spec's `decisions_required`.
Everything 0206 decided for the brief stands.
**Builds on:** [ADR 0218](0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md)
§2/§5 (a later-stage question waits until its stage is live) and §6 (**every question blocks**),
[ADR 0190](0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md) (the decision ledger),
[ADR 0203](0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md) (the wording register),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §4 (a PAT never answers or signs).

## Context

Code review 2026-10-01, item #11. An Analysis or Design reply lists the decisions it still needs
(`decisions_required`, each `{question, owner_persona, why_blocks}`). Those rows only reached the brief log as
"Open: …". Nobody was asked, and the spec could still be signed — the §12 ratify, the §11 ratify, the packet sign
and the Tech Lead's mark-ready never looked at them.

## Decision

The owner, 2026-10-01: **"Ask owner + hold sign (Recommended)" — each open decision becomes a question to its
owner, and the spec can't be signed until all are answered.**

1. Each open `decisions_required` row becomes a routed question to its `owner_persona`, through the same channel
   as every other question: opened now if its stage is live, queued until it is otherwise. Its stage is the stage
   whose sign it blocks — `analysis` for an Analysis reply, `design` for a Design reply. An `unassigned` owner
   falls to the usual assignment chain.
2. A row already asked on the request (same question, any status) is never asked again, so a resubmitted spec
   opens nothing new.
3. While any of these questions for a stage is pending or queued, that stage's spec cannot be signed: the §12
   and §11 ratify, the `feature_spec` packet sign and the Tech Lead's mark-ready each return **409** naming the
   open decisions. The check reads stored rows only — no model call.
4. An answer (or a send-back's reason, the answer of record) moves the row from `decisions_required` to
   `decisions_verified` on every still-draft spec of the request that lists it, with `closed_by_persona` and
   `origin_id` = the question's approval id.

## Rejected alternatives

- **Show the open decisions on the card only.** That is what happened before; nobody answered them.
- **Hold the sign without asking.** A sign nobody can unblock.

## Consequences

- This is the one place ADR 0039's "surfaced, not enforced" yields: the owner explicitly chose to hold the sign.
- The rows' wording is the model's; the Analysis/Design prompt already asks for the owner persona's register.
- No migration, no new column: the marker is `origin: "decisions_required"` on the question inside the
  existing `planning_question` payload, and the ledger move edits a draft packet in place
  (`db.close_packet_decision`, both backends).
