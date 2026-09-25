# Contract — request 03

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md, and
the ADR sections statements #1–#8 landed in. Product shape is closed by ADRs 0212–0214 (C1–C3);
the rest are the implementation-shape calls those ADRs left to the spec. One page.

**Date:** 2026-09-25 · **Statements covered:** #1–#12 (all dispositioned in statements.md; owner ticked every row, #12)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | Every gate shows its artifact per ADR 0212 §1's table, plain layer written by the producer for the one owner; a gate with no artifact yet offers no Approve and the server refuses it (409 "nothing to approve yet — <producer> produces it"); Send back / Reject stay | #1, #4, #5 | Approve over an empty card with a warning; render-time summaries (#4) | ADR 0212 (closed) |
| C2 | Dossier is about one feature; product content only under a product heading with source, version and a link; §12 leads with feature terms (spec layer, then intake layer); nothing written back to product baselines | #2, #4, #7, #8 | Product-scoped §12; render-time glossary filter; literal match on the level-1 dispatch (#7) | ADR 0213 (closed) |
| C3 | A gate points at its artifact (kind, id, version at open) and renders the current one; when it moves, the card leads "changed since this sign-off was asked: vN → vM"; a stale approve gets 409 "it changed — look again"; the gate is never withdrawn | #3, #6 | Withdraw/reopen per ADR 0168 (#6); frozen copy with a note | ADR 0214 (closed) |
| C4 | The open-dossier persona call gains three keys in one prompt change — `terms`, `constraints`, `ux_intent` — and Feature Planning's `feature_spec` payload gains the same three. Each entry is `{text/term, meaning?, source}`; an entry without a source is dropped at parse. The intake layer is stored exactly where that call already stores the feature brief | #1, #2, evidence KNOWN (dossier.py:288-332 produces none today) | Adding the keys in two separate prompt changes (U24 then U25); a new agent (ADR 0212 rejected) | VD |
| C5 | §11/§12 flip signature: the per-section status value stays the string `"ratified"`; a sibling map keyed by section, in the same stored record the ratify route writes, holds `{artifact_kind, artifact_id, version, signed_by, signed_at}`. Both stores (SQLite and Postgres), tenant-scoped, no migration. If that record is not a JSON-held map, the writer stops and returns here | ADR 0212 §4 leaves shape to the spec; evidence `_app.py:5300` | Changing the status value to an object (breaks every reader of `"ratified"`); a new table + migration | VD |
| C6 | Gate pointer lives in the approval's `patch_data` as `artifact_refs: [{kind, id, version}]`; version = the artifact's stored version, or sha256 of its stored content where it has none. A gate is stale if any ref moved. The approve body carries the `artifact_refs` the signer was shown. §11/§12 flips carry and check the version the same way | ADR 0214 §1/§3, ADR 0212 §4 "version or content hash" | New approvals columns + migration; checking only the first artifact on multi-artifact gates (`test_coverage`) | VD |
| C7 | The 409 empty-gate check runs on every gate type in ADR 0212 §1 except `level_1_decision` (its dispatch always exists) and the "as today" row | ADR 0212 §1/§3 | Per-gate opt-in (the next gate would ship blind) | VD |
| C8 | Four steps, one spec each, built in order S1 → S2 → S3 → S4: **S1** = U24 (+ C4's three keys) · **S2** = U25 · **S3** = U26 + U27 + U29 (SPA/docs only, stored data) · **S4** = U28 + U30 merged (both touch the pointer) | unit catalog U24–U30 "worst first", U30 "may merge into U28" | Seven specs, one per unit (U27/U29 are too small to stand alone; U28/U30 would edit the same pointer twice) | VD |
| C9 | The stale Dossier.tsx comment "§12 keeps the single product-scoped artifact" is replaced in S1 | evidence CONFLICTING #1 | Leaving it (contradicts ADR 0213) | VD |

## Steps and acceptance criteria

| Step | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| S1 (U24) | Domain Expert signs this feature's terms | 1 | A new request's §12 card shows "Terms this request uses", each with meaning and source; after planning, "Terms the spec uses" leads, intake beneath | demo on Shown on |
| | | 2 | A term matching the glossary shows that entry under "From the product's §12 — version N" with a Product link; the full glossary is not on the card | demo on Shown on |
| | | 3 | After a §12 flip, the stored record holds version, signer and time; `"ratified"` unchanged | `agent-cli proddb` (or local sqlite query) shows the sibling map row |
| | | 4 | No product §12 text changes when a feature adds a "new to this product" term | product §12 content hash identical before/after, same query |
| S2 (U25) | Security, UX, Tech Lead, PM see something real | 5 | `security_review` shows constraints each with a source; `ux_intent` shows intended look/behaviour; `policy_guardrail` shows rule text, category, rationale, files; `profile_ratification` shows the answers | demo on Shown on |
| | | 6 | On a gate whose producer has not run: empty state names the producer, no Approve button; `POST` approve returns 409; Send back with a reason returns 200 | demo + `curl -s -o /dev/null -w '%{http_code}'` → `409`, then `200` |
| S3 (U26/27/29) | Tech Lead reads the PR evidence; product blocks labelled | 7 | `pr_review` card shows the stored review report; `feature_build_pr` shows ledger, diff summary, `ui_review` outcome; level-1 card shows request, kind, personas, repos | demo on Shown on |
| | | 8 | Every product block on §01/§11/§12 sits under a product heading with source + version + link | demo on Shown on |
| | | 9 | `approval-model.md` § Rules for adding a gate has rule 7 with the ADR 0212 §1 table | `grep -c '^7\.' docs/product/approval-model.md` → `1` in that section |
| S4 (U28/30) | What the signer sees is current | 10 | Re-running the build / QE / planning under a pending gate: the card leads "changed since this sign-off was asked: vN → vM" and shows the current artifact | demo on Shown on |
| | | 11 | Approving with the old version returns 409 "it changed — look again"; with the current version, 200 | `curl` → `409`, then `200` |
| | | 12 | A staleness-reopened §11 sign-off carries the reliability digest, same as hand-opened | demo on Shown on |
| | | 13 | "What earlier steps learned" and the brief appear, labelled unsigned, on every request-bound card incl. `ux_intent`/`security_review` | demo on Shown on |
| Close | The scenario | 14 | Owner walks **Walk** on **Shown on**: every sign-off shows what it decides, about this feature, current, and Approve is impossible over nothing | the scenario demo; owner says "request 03 accepted" |

## Out of scope

- Render-time summarisation, persona-keyed layouts, writing feature content into product baselines (#4).
- Staleness enforcement or timeouts — ADR 0039 stands; only a signature over nothing or over an old version is refused.
- `cloud_change`, `seam_change`, `drift_check`, `planning_question`, `code_correction_patch` cards — they already meet the rule (ADR 0212 §1).
- Tests — none added unless the owner asks (K7).
