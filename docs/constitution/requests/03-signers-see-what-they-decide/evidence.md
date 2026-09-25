# Evidence — request 03

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-09-25 · **By:** DeepSeek Harness · glm-5p3-flash

## SCENARIO TODAY

What happens today at each step of the scenario, where it can be seen (Shown on, if set), as the repo says.
Shown on is "decider proposes", so the walk surfaces below are ADR 0212 §1's table read against the code as it stands.

| Scenario step | What happens today | `path:line` |
|---|---|---|
| I open a feature's request | The dossier page renders the request's sections and gates; each section card resolves its artifact and gate from the dossier's `section_artifacts` and approvals | agent_monitoring/frontend/src/pages/Dossier.tsx:282, agent_monitoring/frontend/src/pages/Dossier.tsx:698-712 |
| At every sign-off I see what I'm asked to decide — about this feature | `security_review` shows one static sentence, not the feature's constraints: "Confirm this feature keeps the security and compliance rules it must not break." | agent_monitoring/frontend/src/pages/Approvals.tsx:1038-1042 |
| (same step) | `ux_intent`, `policy_guardrail`, `profile_ratification`, `pr_review` and `feature_build_pr` have no card branch in the approvals screen — grep for `approval.type ===` matches only `code_correction_patch`, `feature_spec_build`, `section_ratification`, `seam_change`, `drift_check`, `security_review`, `ui_review`, `cloud_change` | agent_monitoring/frontend/src/pages/Approvals.tsx:255-266 |
| (same step) | The §12 Business terms card renders the product-scoped baseline text (`BaselineArtifact`) or a product-glossary empty string — nothing about this feature's own terms; the code comment still says "§12 keeps the single product-scoped artifact" | agent_monitoring/frontend/src/pages/Dossier.tsx:805-816 |
| (same step) | The §12 artifact wire type carries `artifact.source` ("request" \| "packet" \| "baseline_section" \| "build_evidence") and `version`, and the SPA type declares them, but no dossier card renders `source` as a product heading | agent_monitoring/frontend/src/types.ts:629-635 |
| (same step) | The §03 card always renders the highest-version non-superseded `feature_spec` packet; nothing binds the pending sign-off to the packet version it was opened against | agent_monitoring/frontend/src/pages/Dossier.tsx:313-319 |
| In words I understand | A `plain_summary` renders on the test-plan card only when the QE job stored one; no other gate renders a plain-language layer in the SPA | agent_monitoring/frontend/src/pages/Approvals.tsx:669, agent_monitoring/frontend/src/pages/Dossier.tsx:900 |
| As it stands now | `test_coverage` copies build evidence (and the QE test plan) into the gate's `patch_data` once, at gate open; the §10 card reads that copy first | agent_monitoring/api/_helpers.py:4374-4386, agent_monitoring/frontend/src/pages/Dossier.tsx:705-713 |
| I can't approve anything the screen doesn't show me | No such refusal exists today: the §11/§12 ratify route checks section status and sequence but stores only `sections[section] = "ratified"` — no version, no content hash, no signer; and no approve route checks a version for currency (no version-related 409 in the API) | agent_monitoring/api/_app.py:5300, searched `grep -in "409" agent_monitoring/api/_app.py` filtered for "version" → 0 matches |

## KNOWN

- The sign-off sequence default is scope → UX → domain → tech lead → security → tests (`DEFAULT_SIGNOFF_ORDER`), so UX, Domain Expert and Security steps can go live before any spec exists — `agent_monitoring/api/_helpers.py:1417-1441`.
- ADR 0212 §1 carries the binding gate table (gate → owner → artifact → producer → plain layer) and says it becomes rule 7 of `approval-model.md` — `docs/decisions/0212-…md:48-70`. `approval-model.md` § Rules for adding a gate currently has rules 1–6 and no rule 7 — `docs/product/approval-model.md:125-139`.
- ADR 0212 §3: an artifact-less gate shows the empty state, Approve is not offered, the server refuses with 409, Send back / Reject stay available — `docs/decisions/0212-…md:88-97`. No code path implements the 409 today (searched `_app.py` for a version/emptiness 409 on approve routes — none).
- ADR 0212 §4: every signature records artifact kind+id, version or content hash, signer, time; the §11/§12 flips' storage shape is left to the spec — `docs/decisions/0212-…md:103-109`. Today the ratify route stores only the string `"ratified"` — `agent_monitoring/api/_app.py:5300`.
- ADR 0213 §2 defines two feature terms layers (intake layer from the open-dossier persona call, spec layer from a `terms` key in Feature Planning's `feature_spec` payload) and keeps the full glossary off the card — `docs/decisions/0213-…md:46-59`. The open-dossier persona call today computes and stores the persona set, the feature brief and intake `planning_question` gates; it produces no `terms`, `constraints` or `ux_intent` output — `agent_core/cli/dossier.py:288-332`.
- ADR 0213 §3: nothing a feature learns is written back into the product baseline — `docs/decisions/0213-…md:61-65`.
- ADR 0214 §1–§3: gates point at their artifact (kind, id, version at open), the card reads the current stored version, the card leads with "changed since this sign-off was asked: vN → vM", and the server refuses a stale approve with 409 — `docs/decisions/0214-…md:47-70`. No gate stores an artifact pointer/version today; `test_coverage`, `ui_review` and `feature_spec_build` freeze their evidence at open per ADR 0214's own context — `docs/decisions/0214-…md:33-39`.
- ADR 0214 §4: a system-opened (staleness-propagation) sign-off attaches the same evidence as the hand-opened path; today the re-opened path attaches only the substitute flag while the hand-opened path also attaches the reliability digest — `docs/decisions/0214-…md:40-42,72-75`.
- ADR 0214 §5: the learnings ("What earlier steps learned") and the feature brief render on every request-bound gate card, labelled unsigned context — `docs/decisions/0214-…md:77-81`.
- Units U24–U30 are named in the unit catalog as the build units for this request, all **not specced**; U24 is stream `agent-context`, the rest `frontend-ux` — `docs/roadmap/unit-catalog.md:1380-1395`.
- The request's direction change is recorded in the wedge: three rulings became ADRs 0212–0214, with the not-pursued list (render-time summaries, persona-keyed layouts, feature content into product baselines, close digest at decision time) — `docs/status/direction-wedge.md:3131-3145`.
- The SPA already renders a per-gate empty-state pattern naming the producer ("No spec yet — it is written when the tech lead marks the plan ready to build") — `agent_monitoring/frontend/src/pages/Dossier.tsx:321-322`.
- ADR 0213 supersedes by name ADR 0187 §1's table, the §12 row only, and spec phase-b/71 `tasks/01` step 2 — `docs/decisions/0213-…md:6-10`.

## UNKNOWN

- What storage shape the §11/§12 recorded signatures will use — ADR 0212 §4 leaves it to the spec ("both backends, tenant-scoped, a migration only if the spec shows one is needed") — searched: `docs/decisions/0212-…md:103-109`; no spec exists yet (request's Steps table is empty).
- Whether the two backends (`agent_monitoring` and the cloud deployment) share this ratify route's implementation or each carries its own copy — searched: `grep -rn "sections\[section\] = \"ratified\"" .` matched only `agent_monitoring/api/_app.py:5300` outside `build/` and `.claude/worktrees/`; the cloud deployment's app file was not located for this route.
- What the level-1 dispatch card actually renders today in full (ADR 0212's row says "the dispatch: request, kind, personas, repos"; the SPA parses `dispatch` from `patch_data` in two places) — the full field list rendered per field was not itemised — searched: `agent_monitoring/frontend/src/pages/Dossier.tsx:698,1233`.

## CONFLICTING

- Dossier.tsx's code comment says "§12 keeps the single product-scoped artifact" citing ADR 0208 §1 — `agent_monitoring/frontend/src/pages/Dossier.tsx:805-806` · vs · ADR 0213 supersedes the §12 product-only rule and extends ADR 0208's layer pattern to §12 — `docs/decisions/0213-…md:6-13`. ADR 0213 notes ADR 0208 itself never mentions §12.
- ADR 0212 §1's table gives `ux_intent` a defined artifact ("the feature's intended look and behaviour") — `docs/decisions/0212-…md:62` · vs · today's SPA gives `ux_intent` no card branch (only `security_review` and `ui_review` among the section-less persona gates render anything) — `agent_monitoring/frontend/src/pages/Approvals.tsx:255-266,1038-1045`.

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.

- (none yet)
