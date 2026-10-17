# 0252. Design ends with an evidence page; Claude Code checks it against the code in a local Mode A, builds in Mode B, and reports back one way

**Status:** Accepted — decided 2026-10-04 (Mode A session, no request folder); , code built (open demo: see its spec Status line)
**Date:** 2026-10-04
**Stream:** `agent-context`
**Request:** none — a named exception to [ADR 0209](0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md) §1 (see §9). The owner's words are recorded in `~/.claude/plans/local-mode-a-discussion-summary-2026-10-04.md` and in the Verified Decisions of specs phase-b/92–93.
**Amends:** [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) (tool-agnostic bullet), [ADR 0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) (Cursor/Codex plugins), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §1 and §3, [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §3, [ADR 0221](0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) §2 (the plugin's all-in-one run), [ADR 0238](0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) §3. Narrows [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) to the server side.
**Builds on:** [ADR 0227](0227-the-send-direction-gets-a-stateless-ping-and-append-only-session-notes-a-report-channel-never-a-decision-channel.md) (report, never decide), [ADR 0188](0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) (the deterministic decision record), [ADR 0250](0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md) §6 (two mandatory stops), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md).

## Problem

The product brain was signed with claims the code does not back. Example: section 12 says EventSink keeps
"pause, exclusions and persistence in one place", but the code only persists there. The web app checks brain
claims against repo docs, not code, and its verdict on the same claim flipped four times in three days. The
developer's Claude Code is the one place that has the real code open, but today it never tests what the
brain says before it builds, and it sends back only a run report.

## Decision

1. **Analysis and Design stay hosted.** The Design run ends with an **evidence page**. The page lists every
   product-brain and repo-docs statement that this work touches. Each statement is quoted word for word from
   its source and marked "not checked against code". The page is part of the signed `feature_spec` packet,
   so the tech lead sees it on the Design card before signing (ADR 0113).
2. **The local side is one Claude Code skill.** Its instructions tell Claude Code to follow the repo's
   `CLAUDE.md`. Other coding tools are not supported. This amends ADR 0031's "no capability reachable only
   through one vendor's plugin" and ADR 0011's Cursor/Codex plugins. ADR 0008's "`agent_core` never assumes a
   Claude Code caller" still binds the server side.
3. **Local Mode A, before code.** Claude Code tests each evidence statement against the local code. It marks
   each one confirmed, wrong (with `file:line` and what the code does) or not testable (with why). This
   amends ADR 0149 §1: the developer's machine reads code to test claims. Our servers still do all other
   reading.
4. **Questions in Mode A.** The developer answers tech questions in the session. The skill decides by
   complexity: a simple tech question goes to the developer; a complex tech question or an architecture
   question goes to the web app, to the existing tech-lead or architect persona; a product or business
   question goes to the web app, to its existing owner. No new persona and no route change.
5. **The pause has no polling.** After a routed question, the session stops. Each new run of the skill first
   asks the web app whether any question it asked on this request is still pending. If one is, it names who
   has it and stops again. If all are answered, it reads the answers and continues. This is the only two-way
   exchange between Claude Code and the web app. A routed question is conditional, so ADR 0250 §6 (two
   mandatory stops) stands.
6. **Local Mode B.** Code, tests, then a PR — the existing build steps.
7. **After the code, one way.** Claude Code sends one **build record** with its run report: the developer's
   tech answers, each evidence statement's result, and what it changed. The web app writes; nothing goes back
   to Claude Code. The build record is a report, never a decision (ADR 0227). It is shown inside the digest's
   deterministic decision record (ADR 0188), which the close already reads.
8. **No AI-to-AI channel.** Claude Code reads extra facts through the existing context read and asks people
   through the existing question channel. The web app runs no model to answer Claude Code.
9. **No local Design.** The plugin's local Design drafting (the `feature-planning` skill) is retired. This
   amends ADR 0149 §3, ADR 0152 §3, ADR 0221 §2's plugin all-in-one run, and ADR 0238 §3's local planning
   use. The `submit-plan` route stays, so old plugin versions keep working.
10. **Requests already past Design** have no evidence page. The skill says "no claims to check for this
    request", skips the claim test, and builds as usual. Nothing re-runs.
11. **Exception to ADR 0209 §1.** This work has no request folder and its specs carry no `**Request:**` line,
    by the owner's choice. The owner's words are cited from the discussion summary named above.

## Rejected alternatives

- **Local Design by default with a hosted fallback, or a per-request choice.** Two Design paths to keep
  correct. The owner said "design happens in app only".
- **A tool-agnostic `agent-cli`-only local runner.** The owner: "let it be claude code skill … lets not
  complicate this".
- **A local skill that writes repo docs or the brain after merge.** The owner: "local claude passes all info as
  part of digest web app writes thats it".
- **An AI on the web side that answers Claude Code.** It adds cost, loops and a second decider.
- **In-session polling for an answer.** The owner: "i dont what any polling".
- **The app refusing tech questions from Claude Code.** The owner chose a skill rule only, with no new persona.
- **Business questions in Claude Code.** PM and domain answers stay in the web app.

## Consequences

- Specs phase-b/92 (the evidence page) and phase-b/93 (the local skill and the build record).
- A plugin and CLI release is needed before customers get the skill (ADR 0228). Every server change is
  additive, so an old plugin keeps working against the new server.
- The help page "Do I have to use Claude Code? No." is rewritten.
- The close's use of the build record is [ADR 0253](0253-the-close-writes-a-brain-card-only-for-a-code-backed-behaviour-change-or-a-wrong-claim-and-each-section-shows-when-it-was-last-checked-against-code.md); retiring the web app's own claim check is [ADR 0254](0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md).
