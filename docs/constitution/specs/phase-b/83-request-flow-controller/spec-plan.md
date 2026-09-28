# Spec Plan: the corner pop-up is the request's one control surface — a flow controller, hosted planning runs Analysis first, refusals in the reader's register

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U40** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S10**.
**Governing ADRs:** [0221](../../../../decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) (this session's rulings) ·
0219 §1–§5 (extended by 0221 §1) · 0217 §3 (built at the hosted entry point, not re-decided) · 0218 §7 / C12 (extended by 0221 §3) · 0220 (turn engine, unchanged).
**Status:** `built` · 2026-09-28 · unit U40 · decisions closed 2026-09-27 (ADR 0221, VD1–VD9). Both tasks built, **committed `8eb519f` and deployed 2026-09-28** (deploy run 36343675050 green; the live request-page bundle carries the new pop-up text): `tasks/01` (server) makes hosted `level-2` run Analysis, the §12 → Design job names its repo, and 19 refusal sites read `REQUEST_REFUSALS`. `tasks/02` (SPA) adds `requestFlowController` in `pages/requestFlow.ts`; the pop-up holds every item (read-only when the viewer can't act), the page has no controls, and every item says `About: <stage>`. **Unverified:** `pytest` was not run (owner, #56/#61), and the hosted walk / browser walk (EC 01-9, 02-7) is still owed on the live app.

---

## Start here

| Session | Task files | Migration | Notes |
|---|---|---|---|
| A | `tasks/01` | none | server only: hosted planning runs Analysis, the Design enqueue names its repo, the refusal register map |
| B | `tasks/02` | none | SPA only: `requestFlowController`, the pop-up holds every item, the page has no controls, stage label on questions |

The two sessions are independent (neither reads the other's output) and may run in either order.
**Deploy both together**: pushing to `main` deploys to app.vyomgrid.com
(`.github/workflows/deploy-dashboard.yml`), and never without the owner asking (K8).

Test baseline: last recorded `686 passed / 3 failed / 12 skipped` (the 3 are pre-existing cbm
daemon-contention onboarding tests). A `pytest` run for the 2026-09-27 changes is still owed by
the owner; Mode B records whatever baseline it finds and says so if it differs.

## Verified Decisions

- **VD1 — one client-side controller** (#49). `requestFlowController(dossier, viewer)` is a pure
  function in a new file `agent_monitoring/frontend/src/pages/requestFlow.ts`. `viewer` =
  `{ userId, assignedToMe, isAdmin }`. It reads only fields already on the `Dossier` payload and
  returns `{ liveStageKey, items }`. Each item is
  `{ id, kind: "question" | "signoff", stageKey, persona, assignedTo, mine, canAct, ... }`, sorted
  mine first, then by stage order as served in `dossier.stages`. `RequestActionDock`, `RequestDecisions`
  and the "Waiting on you" box all render from it. `dockItems`, `isMyGate` and every other private
  "is this mine" filter in `Dossier.tsx` are deleted. **No server field is added** — if Mode B finds
  one is genuinely missing, it stops and asks (K1).
- **VD2 — the pop-up holds every item** (ADR 0221 §1, #50). The dock tabs are the controller's full
  `items`, not only `mine`. A tab with `canAct` false renders its content with no action controls
  and a one-line "For <persona> — only they or an admin can answer" in place of the buttons.
  `canAct` = admin, or `assignedTo === userId`, or the persona is in `assignedToMe`. This is the
  same rule `RequestDecisionCard` already passes to `ApprovalCard`'s `canDecide`, moved into one place.
- **VD3 — the page has no controls** (ADR 0221 §1). `RequestDecisions` renders read-only status
  rows (title, who it is for, stage, age) — no `ApprovalCard`, no buttons. It keeps its
  `id="decisions"` anchor. `ScopePanel` and `level_1_decision` stay exactly as they are (phase-b/81's
  carve-out, not re-opened here).
- **VD4 — a question names its stage** (#48). Every question tab and every read-only question row
  shows `About: <stage label>`, where the label comes from the served `dossier.stages[].label`,
  matched on `patch_data.questions[0].target_stage`. It is omitted when there is no `target_stage`
  (legacy questions); never guessed. Sign-off tabs show their section's stage the same way.
- **VD5 — hosted planning runs Analysis** (ADR 0221 §2, #51). `cmd_level_2` passes
  `planning_phase="analysis"` in place of `"full"`. Nothing else about `level-2` changes. The `full`
  phase and its `[]` default stay for `plan` runs outside a request.
- **VD6 — stuck requests are not repaired** (#52). No migration, no re-run job, no change to §12's
  Send back. The implementation log names this as a known, accepted consequence.
- **VD7 — the refusal register map** (ADR 0221 §3, #53). There is one map,
  `REQUEST_REFUSALS: Dict[str, Dict[str, str]]`, in `agent_monitoring/personas.py`, keyed by a
  refusal key and holding `{"tech": ..., "plain": ...}`. It has one reader,
  `refusal_text(key, persona)`, which returns `tech` when `persona in TECHNICAL_PERSONAS` (the
  existing set, `personas.py:165`) and `plain` otherwise. The persona is the **gate's or section's
  persona** — the one the refused item is for — not the viewer's (an admin acting on it reads that
  persona's wording). No model call. An import-time check (the same pattern as
  `_validate_gate_question_routing`) raises if any key lacks either wording.
  `SECTION_ARTIFACT_MISSING_REASON` is folded into this map and deleted.
  **Scope — "every request refusal":** every 403/409 a person can hit while acting on a request's
  gate, section or question. That covers `POST /api/dossiers/{id}/sections/{section}/ratify` and
  `/send-back`, and `POST /api/approvals/{id}/approve`, `/reject` and `/decision` when the approval
  belongs to a request (one the `GET /api/dossiers/{id}` payload lists in `approvals` — reuse that
  route's own selection, do not write a second one), including the
  `DossierGateForbidden` / `ValueError` messages those routes surface via `str(exc)`. Input-shape
  errors (empty reason 400/422, 404) are out of scope. `tasks/01` step 1 turns this into an exact
  list.
- **VD7 list (2026-09-27, `tasks/01` step 1 — traced before any code).** In-scope state refusals,
  one key each in `REQUEST_REFUSALS`. Persona = the refused item's persona. The level-1 rows have no
  single persona, so they read `plain` (`persona=None`).

  | key | current text (abridged) | raise site(s) |
  |---|---|---|
  | `not_ready_to_sign` | "Section '…' is not ready to sign" | `_app.py` ratify route |
  | `artifact_missing_11` | "a spec and task file are not both present yet" | `_app.py` ratify via `SECTION_ARTIFACT_MISSING_REASON` |
  | `artifact_missing_12` | "requirements and acceptance criteria are not both present yet" | same |
  | `not_live_yet` | "This sign-off is not live yet — an earlier step is still open" | `_app.py` ratify + send-back |
  | `not_waiting` | "This sign-off is not waiting for a decision" | `_app.py` send-back |
  | `not_yours` | "Persona '…' on dossier … is not assigned to you…" / "This step belongs to the '…' slot…" | `_helpers._require_assigned_or_substitute`, `_require_persona_or_admin` |
  | `level1_not_eligible` | "None of (…) on dossier … is assigned to you…" | `_helpers._require_level_1_eligible_or_substitute` |
  | `level1_requester` | "The level-1 decision is resolved by another stakeholder, not the requester" | `_helpers._require_not_requester` |
  | `level1_preparing` | "This request is still being prepared…" | `_helpers._approve_level_1_decision` |
  | `level1_signers_pending` | "…required sign-offs are still being suggested…" | same |
  | `level1_order_pending` | "…sign-off order is still being finalized…" | same |
  | `not_pending` | "Approval … is not pending (status=…)" | `_helpers.approve_approval`, `reject_approval`, `resolve_approval_decision` |
  | `nothing_to_approve` | "nothing to approve yet — Product Understanding produces it" / "…its section's artifact does not exist" | `_helpers._require_nonempty_gate_artifact` (security_review, ux_intent, section fall-through) |
  | `artifact_changed` | "it changed — look again" | `_helpers._require_current_gate_artifact` |

  **Out of scope, left as is** (named so their remaining hits are not read as misses):
  - "No acting identity…" — unreachable for a signed-in person.
  - The `ui_review` "no locatable dossier" refusal — by definition not on a request.
  - The cloud-change, `sre_ops` and section-ratification refusals, and the `policy_guardrail` /
    profile "nothing to approve" refusals — product-level gates, which the contract puts outside any
    request.
  - The recycle refusals — a verb the item does not offer, 400/422 input shape.
  - "is not pending" at `_app.py:~4539/~4633` — recommendations/urgency routes, not a decision on the
    item. `_helpers.py:~1065` is a write-result detail, not a raise.
- **VD8 — the Design enqueue names its repo.** The §12 ratify's `plan --phase design` job argv gains
  `--repo-connection-id` (from the Analysis packet's `repo_connection_ids[0]`), so `cmd_plan` runs on
  the per-run clone and never on `/app` (ADR 0015/0149). This is the mechanics of building ADR 0217 §3
  on the hosted worker, not a new decision.
- **VD9 — "Waiting on you" opens the pop-up; every tab says its stage and who it is for** (added
  2026-09-28 in session B, #62). A "Waiting on you" link for one of the viewer's `mine` items opens
  that item's tab in the pop-up and expands it. The tab's open/collapsed state lives in `DossierPage`
  state, never at module level. Every tab opens with `About: <stage>`, and a sign-off tab also opens
  with its title and `For <persona> · <person | Unassigned>`. A question's own card header already
  says who it is for. Tab labels are truncated, with the full text on hover, and a sign-off tab reads
  `<section> sign-off`. Question and answer **wording** for a technical or non-technical reader is
  the server's job (ADR 0203, ADR 0221 §3); this SPA-only spec lays the text out and does not reword it.
  *Amended 2026-09-28 (owner, stream `frontend-ux`, defect report):* the card lists the viewer's **clickable** items (`canAct`, the pop-up's predicate), not `mine` items — a claimed item that isn't the request's `next_action` is not listed, and an admin's clickable unclaimed item is. The card is always visible, with an explicit nothing-waiting line when empty; a not-yet-live stage's item is never listed.
- **VD10 — the assignee picker lives only in the pop-up, and every waiting item says why in plain
  words** (added 2026-09-28, request 04 statement #64/#66–#70; ADR 0222). The page's `SectionCard`
  drops its admin `<select>`/auto-delegation toggle and shows the assignee as read-only text or the
  `Auto` badge — the last control left on the page besides the scope panel. `SignoffTabBody` gains
  that same control, admin-only, under `DockItemHeader`. Every item the controller does not mark
  `canAct` shows a plain-words `waitingReason` (`copy.ts::WAITING_REASON`) instead of, or alongside,
  the existing "For X — only they or an admin can answer" line: the specific server-named reason
  (`Dossier.waiting`) when this is the one item it targets, else a generic "an earlier item on this
  request needs answering first."

## Review Notes

1. **This is the first hosted run of phase-b/77's Analysis → §12 → Design chain.** It has never run
   on the hosted worker: `level-2` always ran `full` before this spec. Expect it to surface more than
   VD8. Anything that needs a product call is stopped and raised, not patched through.
2. **Multi-repo requests.** `level-2` runs once per repo, so a two-repo request gets two Analysis
   packets. §12 ratify reads the last one (`_dossier_feature_spec_packet`), so Design is enqueued for
   that packet's repo only. This spec does not change that. Mode B records whether a multi-repo
   request can be walked, and does not decide how it should behave.
3. **Pre-deploy requests stay stuck at §12** (VD6). A walker who opens one will see the refusal. That
   is expected, not a regression.
4. **The pop-up is now the only action surface.** If it renders nothing, the request cannot be acted
   on. The controller must not return an empty `items` list while `pageDecisionGates` would have
   returned rows. Evaluation criterion 02-5 checks exactly this.
5. **Do not reintroduce a client-side stage list.** Stage order and labels come from
   `dossier.stages` (the S1 invariant).
6. **Known-stale, not fixed here** (docs-only follow-up, owner to ask): phase-b/77's Status line
   still reads `decisions-closed` with no implementation-log entry, although its code landed in
   `d57ca0a`. phase-b/80's Status line and request.md's S7–S9 rows still say "uncommitted / not
   deployed", although they are committed and live.

## Evaluation Criteria

See each task file. The request's scenario Walk (a)–(f) on app.vyomgrid.com is the owner's
acceptance and is owed after deploy. Tests never close it.
