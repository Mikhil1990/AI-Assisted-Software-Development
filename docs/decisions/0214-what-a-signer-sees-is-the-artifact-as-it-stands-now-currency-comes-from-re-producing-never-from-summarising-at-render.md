# 0214. What a signer sees is the artifact as it stands now; currency comes from re-producing, never from summarising at render

**Status:** Accepted — decided 2026-09-25 (owner ruling, request [03](../constitution/requests/03-signers-see-what-they-decide/request.md)). Units **U24**, **U28**, **U30**.
**Date:** 2026-09-25
**Stream:** `frontend-ux`
**Builds on:** [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§2/§5, [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1/§3, [ADR 0168](0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md)
(a sign-off over an outdated version never lands),
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
(a stale approve is refused),
[ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md) /
[ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
(the learnings ledger and the feature brief are the decision-time record of what was learned),
[ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§2 (recycle re-runs the producer).
**Keeps:** [ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) /
[ADR 0188](0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md)
(the close-time digest — unchanged, and not the currency mechanism),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (staleness is
surfaced, never enforced), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[ADR 0196](0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)
(the brief is never signed).
**Extends, without widening:** ADR 0168's idea to request-bound gates, in the form of §3 below. No
gate is withdrawn by this ADR, so 0168's "widening needs another ADR" is respected.

## Context

The owner's ruling, never recorded until now: *what a signer sees must reflect current knowledge —
what has been learned and understood so far on the request — not a snapshot frozen at gate-open.*

Today the brief and the learnings refresh beside the card, but the signed artifact does not:

- `test_coverage` copies the build evidence and the test plan into `patch_data` once, at open
  (`_helpers.py::_open_persona_gate`), and the §10 card prefers that copy (`Dossier.tsx:705-713`).
  A build re-run before sign-off is invisible.
- `ui_review` and `feature_spec_build` freeze their evidence and plan the same way.
- The §03 card always shows the newest `feature_spec` packet, and nothing binds the pending sign-off
  to the packet it was opened against, so a re-cut spec swaps the text under a live gate silently.
- A §11 `section_ratification` re-opened by staleness propagation (`staleness.py`) attaches only the
  substitute flag; the hand-opened path (`_app.py`, section-ratification open) also attaches the
  reliability digest.
- The close digest (ADR 0049) exists only after close, by construction, so no gate ever sees it.

## Decision

### 1. A gate points at its artifact; it does not copy it

A gate records **which** artifact it asks about: kind, id, and version at open. The card reads the
artifact's **current** stored version through that pointer. A copy taken at open is kept only as the
"version at open" record and is never shown in place of the current one.

### 2. Currency arrives by re-producing, and only by re-producing

A newer version exists only when a producer runs again and stores one: a build re-run, the hosted QE
job re-drafting, planning re-running on a recycle or a question answer (planning re-runs already read
the learnings ledger, ADR 0189), re-understanding. Reading the newest stored version at render is
presentation of stored data. **No model call is added at render** — ADR 0113 §2 is unchanged. The
close digest stays a close-time record (ADR 0049 / 0188); it is not what keeps gates current.

### 3. When the artifact moves under a pending gate, the gate stays and says so

The gate is not withdrawn: it is a step in the request, not a question about version N (unlike a
`section_ratification`, ADR 0168). Its card **leads with "changed since this sign-off was asked:
vN → vM"** and the delta where one can be derived (ADR 0113 §5's pattern), with the current artifact
beneath.

The approve carries the version the signer was shown. **The server refuses an approve whose version
is no longer current (409, "it changed — look again")** — ADR 0047's rule, applied to gates. Nothing
blocks, times out or delays the sequence (ADR 0039).

### 4. Re-opened sign-offs carry the same evidence as hand-opened ones

A sign-off opened by the system (staleness propagation) attaches everything the hand-opened path
attaches, through one shared attach step. The §11 reliability digest is never dropped.

### 5. What happened so far shows on every request-bound card

ADR 0189 §3(a)'s "What earlier steps learned" and ADR 0195's brief render on every request-bound gate
card, including `ux_intent` and `security_review`. They are labelled as unsigned context, set apart
from the signed artifact above them (ADR 0196).

## Rejected alternatives

- **Summarise the latest learnings into the card at render.** Rejected — ADR 0113 §2.
- **Use the close digest at decision time.** Rejected — it does not exist until close (ADR 0049),
  and moving it earlier would make it a second, unsigned brief.
- **Withdraw and reopen the gate on every new version** (ADR 0168's literal shape). Rejected — it
  breaks the one-live-step sequence
  ([ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md))
  and creates the queue churn 0168 itself rejected.
- **Keep the frozen copy and add a "may be out of date" note.** Rejected — the signer would still sign
  the old thing.

## Consequences

- `test_coverage`, `ui_review`, `feature_spec_build` and the §03 card read their artifact by pointer
  and version.
- The approve routes for these gates accept and check a `version` field (409 on mismatch).
- The staleness re-open uses the same attach step as the hand-opened path.
