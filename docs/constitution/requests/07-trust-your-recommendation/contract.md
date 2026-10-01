# Contract — request 07

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-01 · **Statements covered:** #1–#8

## Scenario (decider proposed — owner ticked 2026-10-01, #7)

- **Scenario:** "I open a request with a waiting question and see the agent's recommended answer on
  it. I click it, approve, and the answered question then says I accepted the recommendation. The
  brief carries the recommended answer's words, not 'I trust your recommendation'." ☑ (owner 2026-10-01, #7)
- **Shown on:** app.vyomgrid.com after deploy → a request page → its question cards; plus the brief's
  "what happened so far" log on the same page. ☑ (owner 2026-10-01, #7)
- **Walk:** (1) an open-ended intake question shows one proposed answer marked recommended; (2) a
  multiple-choice Analysis question shows its options, one marked; (3) accept the recommendation on
  one and type your own answer on another; (4) both resolved cards and the brief show which was
  which; (5) an admin answering as substitute is shown as a substitute; (6) a sign-off card has no
  recommendation to accept. ☑ (owner 2026-10-01, #7)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | **Every question carries one recommendation.** A choice question keeps 2–4 options, exactly one marked. An open-ended question carries **one proposed answer**, held as a single option marked recommended. Intake (the brief's decisions) gets the same rule and the same `{text, recommended}` shape as planning. A question that arrives without one still opens (degrade, never reject); it just has nothing to accept. | All 8 "trust" answers in prod were on intake questions, and 0 of 50 intake questions had a recommendation (ev KNOWN, prod). The incident's questions were open-ended, so "options only where plausible" alone would have left them empty. | Options only on some questions (today's ADR 0114 §4(a) rule): that leaves the exact questions you trusted with nothing to trust. | ADR (amends 0114 §4(a); 0206 §1's item shape) |
| C2 | **What is recorded:** each answer gets a source, `recommendation`, `other option` or `own words`. The server sets it by exact text match against that question's options. Who and when are the existing `resolved_by` / `resolved_at`. The answer text stored is the recommendation's own words. **No delegation row.** | You still decide each question yourself; you are just choosing the agent's answer. A per-answer source is enough to show it and pass it on. ADR 0053 already keeps the "auto" marker on the payload, not in a table (ev KNOWN). | A delegation table (who/what/when): that models a standing hand-off that did not happen, and it duplicates `resolved_by`/`resolved_at`. Chosen text only: it cannot be told apart from your own words, and the incident's picked recommendations rested on wrong docs (ev KNOWN). | ADR (same ADR as C1) |
| C3 | **Who:** only the person the question is assigned to, or an admin standing in under ADR 0045 (shown as a substitute). One question at a time; there is no "trust all" and no standing per-persona setting. **Never:** sign-offs (they are not questions, ADR 0035), and auto coverage (ADR 0198 §3 stands; a model never answers). Every question kind allows it. | Keeps "only a human decides" intact: a person clicks it each time. | A standing "trust the agent for this persona" setting: that is a model answering for you, which ADR 0198 §3 forbids. Blocking certain kinds (e.g. security): each one is still a human choice, and it adds a rule nobody asked for. | ADR (same ADR) |
| C4 | **What you see:** on an open question, the recommended option has the existing "recommended" badge; clicking it only fills the box (ADR 0114 §4(a), never preselected). On an answered question, the answer shows with a short tag: "Recommendation accepted — <name>, <date>", "Picked an option — <name>, <date>", or "own words". A substitute adds "(as substitute)". (amended 2026-10-01: C4 did not say what an answer from another option shows; the owner chose its own tag, statement #8) | ev SCENARIO TODAY: the resolved card shows bare text today. | A separate "Trust" button that submits at once: it would bypass the empty answer box ADR 0114 keeps. | VD |
| C5 | **Passed on:** the brief line and the re-run answers file show the source: `A (recommendation accepted by <name>): <text>`, `A (option picked by <name>): <text>`, or `A (own words, <name>): <text>`. (amended 2026-10-01: the other two sources' lines, statement #8) A typed "I trust your recommendation" is stored as typed (`own words`); nothing parses it. | The next producer must know an answer was the agent's own guess accepted, not new knowledge. | Parsing "trust" phrases into acceptance: guesswork on free text. | VD |
| C6 | **Old rows:** no backfill. The 8 existing "trust" answers stay as stored. | Nothing reads them as live work. | Rewrite them: there is no recommendation to put in their place. | VD |
| C7 | **Corrections, no new decision:** (a) #13's "questions carry no options" is true for intake only; planning questions already carry options and a recommendation. (b) U19 session A is built (log 2026-09-24), not "not built". Both go in a dated ledger line in the correction ledger. (c) ADR 0206 §1's `blocking` is superseded by ADR 0218 §6 (later, built); no amendment. ADR 0218 is untouched: an accepted recommendation is an answer and unlocks the stage like any other. | ev CONFLICTING ×3 | Leaving the ledger saying "no options" | ledger |
| C8 | **Size:** one spec, no migration (the source rides in the existing answers payload), one Mode B session. | ev KNOWN: answers live in `patch_data` | A new column/table | VD |

## Steps and acceptance criteria

| Step | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| S1 producers emit a recommendation | Walk 1–2 | A1 | The intake prompt and the planning prompt both ask for exactly one recommended answer per question, an open-ended one as a single proposed answer | grep of both prompt texts; one stub-model intake run shows `options: [{text, recommended: true}]` on an open-ended item |
| | | A2 | An intake option is `{text, recommended}`, never a bare string; the card shows its text | stub intake run → question card in the browser shows the button text and the "recommended" badge |
| | | A3 | A question without a recommendation still opens, with no button | stub run with one bare question → gate opens, card shows only the text box |
| S2 record, show, pass on | Walk 3–6 | A4 | Approving with the recommended option's text records source `recommendation`; another option `other option`; anything else `own words` | approve three questions via the API → `patch_data` shows the three sources |
| | | A5 | The answered card shows "Recommendation accepted — <name>, <date>" or "own words"; an admin substitute shows "(as substitute)" | browser, two accounts |
| | | A6 | The brief log and the re-run answers file carry the source line | brief log on the request page; the `--clarifying-answers` file content |
| | | A7 | Sign-off cards and the auto job are unchanged | `git diff` touches no sign-off branch and no `auto-persona-decision` code; auto still refuses on a pending question |
| | | A8 | The scenario demo on **Shown on**, covering **Walk** 1–6 | owner, on app.vyomgrid.com after deploy |

## Out of scope

- A standing or batch "trust the agent" setting (C3), and any auto answering (ADR 0198 §3).
- Product (onboarding) questions: they already record `answer_option` separately (ev KNOWN).
- #8 (the spec waits for its questions) and #11's remaining U19 sessions: their own ADRs and specs.
- Backfilling old answers (C6).
