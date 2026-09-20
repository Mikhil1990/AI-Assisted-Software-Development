# tasks/03 — SPA: repo checkboxes and the no-match state on the level-1 card; the docs reconcile

**Stream `agent-context`. No migration. No new tests (K7).** Touches
`agent_monitoring/frontend/src/pages/Dossier.tsx` (the `Level1ApprovalCard` component block,
`:596+`), `agent_monitoring/frontend/src/lib/api.ts` (the approve call's body), and the docs
reconcile set below. No backend change (tasks/01–02 are done first).

## ⚠️ Before you start

- Read [ADR 0177](../../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
  §1–§2 and the spec's §Verified Decisions (VD1, VD5, VD10) and §Review Notes (note 5) in full.
  **Closed, not choices:** repo checkboxes seeded from `dispatch.repos`, absent payload ⇒ computed
  set stands (VD1); the no-match state is prominent and **non-alarming** — no warning colour, no
  blocking affordance, no extra confirmation (note 5).
- Read the level-1 card block in `Dossier.tsx` (`:596` onward) in full. The persona checkbox pattern
  (`:769`, `ratified` state set seeded from the proposed set) is the exact pattern to extend — the
  repo state seeds from `dispatch.repos`, not from nothing.
- Read the card's existing scope render (`:669`, the `aboutScope` string) — today the no-match note
  is folded into it; this task gives the fallback its own state **and stops folding it** (the
  matched note can stay in the scope string).
- Read `docs/architecture/workflows/02-persona-work-cycle.md` rows 4 and 7 and `map/05`'s
  level-1 rows before editing them — the reconcile edits the *built* description, after the build.

## Steps

1. **Repo checkboxes.** On the pending level-1 card, render one checkbox per entry in
   `dispatch.repos` (labelled with the connection's repo name where the page already resolves it),
   seeded **checked** from the dispatch. The approve body carries `ratified_repos` only when the
   signer changed the set from the computed default — mirroring how `ratified_personas` is sent;
   `api.ts`'s approve call gains the optional field. An all-unchecked state is submittable (VD2) —
   the button label may say what that means ("approve with no repo executing"), but no dialog, no
   extra step.
2. **The no-match state.** When the dispatch's `note` reports the no-match fallback (match
   `matched no block` in the note text — the payload string is authoritative), render a distinct
   inline state above the checkboxes: **"matched nothing — every repo proposed"** plus one line of
   consequence ("approving as-is proposes every connected repo; un-tick what doesn't apply"). Plain
   informational styling; never an error tone. The matched case keeps today's presentation.
3. **Docs reconcile (VD10):**
   - `docs/architecture/workflows/02-persona-work-cycle.md` **row 4**: the approve form now lists
     "persona checkboxes, a kind selector, **repo checkboxes seeded from the dispatch (ADR 0177)**,
     and the dispatch"; a dropped repo's packet is withdrawn and its queued job cancelled. **Row 7**:
     note the dossier-scoped link/auto-resolve/pre-seed (one sentence, anchored to ADR 0177).
   - `docs/constitution/product/map/05-surface-map.md`: the level-1 approve row gains
     `ratified_repos` on the request body.
   - `docs/constitution/product/map/03-runtime-flows.md`: the level-1 → level-2 flow notes the
     ratified-set fan-out, the withdraw-on-drop, and the dossier-scoped answer pre-seed.
   - `docs/product/approval-model.md`: where packet statuses are described, note that a
     `repo_handoff` becomes `withdrawn` (reason recorded) when a level-1 drop removes its repo —
     `superseded` still means a replacement exists.
4. Run the verification below; append the dated `phase-b-implementation-log.md` entry.

## Evaluation Criteria

- `grep -n "ratified_repos" agent_monitoring/frontend/src/pages/Dossier.tsx
  agent_monitoring/frontend/src/lib/api.ts` → **≥ 1 hit each**; the checkbox state seeds from
  `dispatch.repos` (the seed line is visible in the diff).
- `grep -n "matched no block\|every repo proposed" agent_monitoring/frontend/src/pages/Dossier.tsx`
  → **≥ 1 hit** rendering the dedicated state; the `aboutScope` join (`:669`) no longer contains
  the no-match note text.
- `grep -n "ADR 0177" docs/architecture/workflows/02-persona-work-cycle.md
  docs/constitution/product/map/05-surface-map.md docs/product/approval-model.md` → **≥ 1 hit in
  each**; row 4's Human-sees column names the repo checkboxes.
- `uv run python scripts/spec_status_rollup.py --check` → **exit 0** (this spec's Status line
  already reads `decisions closed`; no drift introduced).
- `cd agent_monitoring/frontend && npx tsc -b --noEmit` (or the repo's build task:
  `npm run build`/`pnpm build` as configured) → **clean compile**, no type errors.
- `uv sync --extra dev --extra monitoring && uv run pytest` → **all tests pass**; count reported
  against the tasks/02 after-count (level or better; drift reported, never absorbed).
- The card is demonstrated in the session notes with a screenshot or pasted JSX render of both
  states: the no-match fallback card (prominent state + all-checked boxes) and an edited-set
  submission (one repo un-ticked, payload showing `ratified_repos`).

## Close the loop

- One dated entry in **`docs/status/phase-b-implementation-log.md`** — the spec's final task, so the
  entry also flips nothing itself: the Status line below is already `decisions closed …; ready to
  schedule`; the **build** session that completes tasks/01–03 flips it to `built` per CLAUDE.md §2.3.
- No `direction-wedge.md` write — ADR 0177's decision line was recorded at decision time; no
  direction changed in this spec (the two-level structure, the LLM-free join and ADR 0108's shape
  are all preserved).
