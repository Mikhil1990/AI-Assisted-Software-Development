# Task 01 — collapsible blocks, live expanded by default, action footer removed

**Spec:** [phase-b/80](../spec-plan.md) · **Unit:** U37 · **Request:** 04, step S7

## ⚠️ Before you start

- Read the spec plan's **Start here**, **Verified Decisions VD1–VD5**, and **Review Notes** in full —
  the seed source, the toggle shape, and the deletion scope are decided; do not re-derive them.
- Read [ADR 0219](../../../../../decisions/0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md)'s
  Review section (2026-09-27, §1) — it names the exact lines this task touches.
- **Do not deploy this task's change to production ahead of S8** (the corner pop-up spec, not yet
  written). Landing it on `main` is fine; going live on app.vyomgrid.com before S8 exists leaves no
  way to sign off, send back, or answer any section-backed gate — say so plainly if S8 has not landed
  by session close.
- This is an SPA-only change. Touch nothing under `agent_core/`, `agent_monitoring/api/`, or any
  migration file.
- Before deleting anything, read `SectionCard`'s current live-detection fallback for a non-sequenced
  dossier (`dossier.request_sequence?.sequenced` false) — it already exists (used by
  `EarlierLearnings`'s own `live` prop at Dossier.tsx:1057-1063) and must be preserved, not replaced.

## Steps

1. **Read `SectionCard` in full** (`agent_monitoring/frontend/src/pages/Dossier.tsx`, starting at
   line 634) before editing anything.
2. **Add a per-card `expanded` toggle (VD1, VD2).** A local `useState<boolean>`, seeded once at mount
   from the same live-state expression `SectionCard` already computes for `EarlierLearnings`'s `live`
   prop (lines 1057-1063: `dossier.request_sequence?.sequenced ? sequenceStep(dossier,
   section.persona)?.state === "live" : <existing fallback>`). Reuse `Reveal`'s chevron-button visual
   shape (`components/card-parts.tsx:54`) — either wrap the card body in `Reveal` itself or lift its
   markup into a shared piece both use; either is acceptable as long as no second disclosure visual
   language is introduced. Collapsed state shows the block's header/status only; expanded shows the
   full content it renders today (handover content, who signed, learnings, etc. — everything except
   the footer this task removes).
3. **Delete the action footer (VD3).** Remove the `<footer className={CARD_FOOT}>...</footer>` block
   at lines 1085-1137 in full: the `canActDirectly` "Sign off" button, the send-back composer
   (`sendingBack`/`backReason` state and its textarea/buttons), and the `<DecisionActions
   approval={gate} .../>` call. Remove the now-unused `busy`/`sendingBack`/`backReason` state
   variables and the `DecisionActions` import if nothing else in this file references them — grep for
   `DecisionActions` across the file first to confirm before deleting the import.
4. **Keep informational status lines, drop interactive ones.** The `waitingOnEarlier`/
   `waitingOnSomeone` text (inside the deleted footer) may be kept as plain read-only text elsewhere in
   the card's body — it is status, not an action. Do not keep any `<Button>`, `<textarea>`, or
   `<DecisionActions>` anywhere inside `SectionCard`.
5. **Leave `RequestDecisions`/`pageDecisionGates`/the "Waiting on you" box untouched (VD4)** — do not
   edit, move, or reference them from `SectionCard`.

## Evaluation Criteria

1. `dossierSections(dossier).map(...)` still renders one block per section, top to bottom; each block
   mounts collapsed unless its own live-state read (step 2) is true.
2. `grep -n "DecisionActions" agent_monitoring/frontend/src/pages/Dossier.tsx` shows no reference
   inside `SectionCard`'s body; the import line itself is gone if no other function in the file uses it.
3. `grep -n "Sign off\|Send back" agent_monitoring/frontend/src/pages/Dossier.tsx` inside
   `SectionCard`'s function body returns nothing.
4. `git diff --stat` for this task touches only files under `agent_monitoring/frontend/src/` — no
   server route, no migration, no `agent_core`/`agent_monitoring/api` change.
5. `git diff` shows no hunk touching `RequestDecisions` or `pageDecisionGates`.
6. Browser walkthrough on the local app: open a request with at least two sections; the live one
   renders expanded on load, the rest collapsed; clicking any block's header toggles it independently;
   no block shows a button of any kind.
7. `uv run pytest` passes at the recorded baseline count (no Python code touched — name any unexpected
   movement rather than assuming none occurred).
