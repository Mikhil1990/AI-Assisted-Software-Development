# 0237. A close proposal waits on its sign-off card; §09 lists both kinds of record; §09's contradictions use the claim check

**Status:** Accepted — owner rulings 2026-09-30 (U43 + D19 Mode A session, docs lane, stream `agent-context`); code built — units U43 + D19 **Changed 2026-10-18 (owner review):** §2's use of the claim check no longer holds: [ADR 0254](0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md) retired it. §1 (close proposal waits on its card) stands.
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md) (statements #44–#46)
**Extends:** [ADR 0154](0154-the-architects-sections-are-captured-from-real-records-section-09-from-the-customers-own-decision-records-02-04-06-08-from-closed-features.md)
§1 (§09's sources, §3 below; how a contradiction is found, §3 below) and §2 (how "rejecting leaves the
section unchanged" is kept, §1 below); [ADR 0235](0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) §4.
**Relies on:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a
person ratifies), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §5
(the resolve path is the only writer of `ratified`), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
(the signer sees what they sign), [ADR 0168](0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md),
[ADR 0231](0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md) §4,
[ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) §2.

## Context

ADR 0154 §2 says a closed feature's proposal opens a sign-off request, "Rejecting it leaves the section
unchanged. Approving it writes the proposed text as the section's new ratified version." The code has
no such card. Every sign-off card today signs the section's **current** text: drafting writes a new
`observed` version first, and rejecting leaves that text in place (`agent_monitoring/api/_helpers.py:6647-6680`,
`db_sqlite.py:2914-2996`). Nothing ever opens the first card of a brand-new section
(`staleness.py:79-111` only reopens). Sections 02/04/06/08 have no deriver (ADR 0154 §3), so text
written there and then rejected would stay live with nothing to replace it.

ADR 0231 §4 makes our own flow's code-level decisions repo ADRs in the repo docs and says brain §09
lists decision records with a link. ADR 0154 §1 lists only the customer's own records. It also says a
contradiction between the code and a record is attached to the §09 sign-off, without saying how one is
found.

## Decision

### 1. A close proposal waits on its card; the section changes only when a person approves it

- A proposal is carried **on the sign-off card**, not written to the section. The card holds the
  proposed text, the version it was proposed against (0 when the section has no row yet), the lines of
  the signed record that state the change, and the request it came from.
- **Approve** writes the proposed text as the section's next version and ratifies that version in the
  same resolve. If the section moved since the card opened, the approve is refused, as every sign-off
  card is today.
- **Reject** writes nothing. The section, its version, its signatures and its notes are unchanged.
- The card shows before → after (the current text, or "no text yet", against the proposed text) and,
  for 01/03/12, the claim marks of the proposed text.
- It never blocks or reopens the closed request (ADR 0154 §2, ADR 0235 §4).

### 2. §09 lists both kinds of real record

§09 lists every decision record that exists: the customer's own (read from the mirror, ADR 0154 §1) and
the repo ADRs our flow writes when a request ships (ADR 0231 §4, ADR 0235 §3). Each entry links to where
the record's content lives. Nothing is inferred from code or history; with neither kind present there is
still no §09 row.

### 3. A contradiction in §09 is found by the brain-claim check

Each §09 entry's one-line decision is checked the way ADR 0236 §2 checks a `where` claim: the AI compares
it with repo-docs lines and must cite them, and code verifies the citations. A cited contradiction shows
on the §09 card as "the code docs say otherwise" with those lines. The record is never rewritten, and
§09 offers no keep/remove: a record is what was decided, not a description of the code (ADR 0154 §1).

## Rejected

- *Write the proposal as an unsigned version now* (how drafting works today): a rejected proposal would
  stay the section's live text, and 02/04/06/08 have nothing that ever replaces it.
- *§09 lists only the customer's records*: our own decisions would reach the repo docs but never the brain.
- *No contradiction check in this unit*: part of ADR 0154 §1 would stay unbuilt with a check already built.

## Consequences

- The sign-off resolve path gains one branch, for a card carrying a proposal. Every other card resolves
  as today.
- One more AI call when §09 is drafted, on the brain-claim model key (class B).
- No migration: the proposal rides on the card, and §09 marks use U42's table.
