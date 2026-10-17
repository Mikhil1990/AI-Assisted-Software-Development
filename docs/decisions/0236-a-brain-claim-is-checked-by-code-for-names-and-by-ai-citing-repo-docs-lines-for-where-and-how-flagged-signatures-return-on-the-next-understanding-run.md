# 0236. A brain claim is checked by code for names and by AI citing repo-docs lines for where and how; flagged signatures return on the next understanding run; a signer's keep or remove is applied by code

**Status:** Accepted — owner rulings 2026-09-30 (U42 Mode A session, docs lane, stream `agent-context`); nothing built — unit U42, spec [phase-b/85](../constitution/specs/phase-b/85-the-brain-checked-against-the-code/spec-plan.md); §2 amended by [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) (2026-10-02: route claims need a route link; an unlinked name is searched for in code) **Changed 2026-10-18 (owner review):** Retired by [ADR 0254](0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md): the web app's brain-claim check is removed and its stored marks dropped. Read this ADR as history.
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md) (statements #30–#37)
**Amends:** [ADR 0234](0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md)
§1 (how a claim is checked), §2 (what keep/remove does), §3 (the acceptance case and what starts the re-check).
**Extends:** [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) and
[ADR 0170](0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md)
— one human edit of section text, applied through the same change-list applier.
**Relies on:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §2,
[ADR 0168](0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md) (a pending sign-off is withdrawn when its section moves),
[ADR 0233](0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md) (the repo docs and their verified links).

## Context

ADR 0234 decided that brain claims about the code are checked against the repo docs before sign-off,
reusing the audit's extraction and checks, and that signed sections are re-checked once. The U42
Mode A session read the evidence ([evidence.md](../constitution/requests/05-product-brain-and-repo-docs-from-code/evidence.md) § U42 sweep) and found four assumptions that don't hold:

- **The acceptance claim is half true.** At personalAgent HEAD `5b9fd8a`, `EventSink` exists and both
  collectors emit into it. Only "pause, exclusions and persistence live in one place" is false: pause is
  checked in each collector, and exclusions are applied by the notification mapper.
- **The audit's extractor cannot see that half.** Its prompt emits only route, table, guard or env-var
  claims with a literal target, and drops any rule "with no literal a text search could find"
  (`agent_core/prompts/audit_promises/system.md`). On §12 it would mark `EventSink` found and never
  extract the false half.
- **Nothing lets a signer change section text.** The only writers are drafting and ingest.
- **No trigger exists for a "once" re-check.** The stale-signature path fires only on a version bump.

## Decision

### 1. The acceptance case is the "one place" half

personalAgent's signed §12 returns as **needs re-signing** with "pause and exclusions live in one place"
flagged **from your docs, not found in code**. In the same check, `EventSink` itself is marked **found
in code** with its link. That second mark proves the check does not raise false alarms. Statement #30.

### 2. Code checks names; AI judges where and how, but only by citing repo-docs lines

Every claim ends with one of three marks: **found in code** (with its link), **from your docs, not
found in code**, or **not checked** (with the reason).

- **A name, route or env var** is checked by code against the repo docs' **verified** links (ADR 0233).
  A stale or unverified link never makes a claim found.
- **A where or how claim** ("lives in one place", "all X go through Y") goes to a bounded model call
  given the repo-docs lines that share its words. The model must cite line numbers. Code then checks
  that each cited line exists and carries a verified link.
  - Backed with a valid citation → found.
  - Contradicted with a valid citation → flagged.
  - Anything else → not checked.
- A claim no rule can check (a table, a repo whose docs failed) is **not checked**, never found.

The model extracts and cites; code decides the mark (ADR 0006, as the audit does in ADR 0171 §3–§4).
Statement #31.

### 3. No ship-time job: the next understanding run checks, and flagged signatures return

There is no separate trigger. The check runs as its own step after the repo docs are written: at the
end of setup, and at the end of **Re-run understanding**. It checks any 01/03/12 version not yet
checked, so already-signed versions are checked the next time an admin clicks Re-run understanding.

A signature made **before** the check that flagged its version returns to its signer as **needs
re-signing**. It goes through the stale-signature path's own store calls (mark stale, open a fresh card
for the same person), and the stale-signature code itself is not changed. A version whose claims are
all found or not checked stays signed and untouched. A signature made after the signer saw the flags is
never returned for them, so the re-check happens once by construction. Statement #34.

### 4. Keep as a plan or remove is applied by code, then the new version is signed

For each flagged claim the signer chooses **Leave**, **Keep as a plan** (the line is rewritten as a
plan), or **Remove**. All choices go in one submit.

Code applies them through the change-list applier (ADR 0169/0170): §12 by amending or dropping the
term's row, 01/03 by rewriting the exact sentence. The result is one new version, which the card then
asks to be signed. Nothing changes until a person clicks, and signing is never blocked (ADR 0039).

This is the only way a person changes section text. The drafting pass (ADR 0048) stays the only other
writer. Statement #35.

## Rejected

- *Flag the whole EventSink entry*: false at HEAD, and it would train the check to call real code missing.
- *A code-only keyword rule for where claims* (every line mentioning "pause" must link to the owner's
  file): raises false alarms on common words ("emit" links every collector) and misses anything
  worded differently.
- *Marks on the sign-off gate's `patch_data`*: the gate a redraft opens is created inside drafting,
  before any check can run, so those marks would be missing unless the stale-signature code were edited.
- *Marks in the `wiki_pages` cache*: the unscoped wiki listing would show them to every wiki reader.
- *Check when the card is opened*: the card would wait on a model call, and a failure would land on
  the card, not in setup.
- *An operator command or a deploy step for the re-check*: one more job to build, or model calls
  inside a release.
- *Record keep/remove and let the next redraft honour it*: reaches into drafting inputs, and the fix
  only shows after another run.
- *Flags with no keep/remove*: drops ADR 0234 §2.

## Consequences

- One migration (`0069_section_claim_checks`), one module, one prompt pack, one config key
  (`brain_claims`, class B), one added read field, one write route, one card panel. The spec's
  Verified Decisions carry the implementation shape.
- A 01/03 redraft replaces whole subsections, so when inputs change it can bring back a removed claim.
  It is then flagged again. Accepted.
- The first Re-run understanding after this ships may return several signed sections at once. That
  is the intended one-time effect.
- ADR 0171's manual Run audit, its extraction prompt and its report are unchanged. Only its checker's
  method is reused.
