# Step 2 — the parts tree stops shouting (session prompt)

**Session declaration:** stream `frontend-ux`. Code lane — this is `/tech-change`, so run that skill and follow its docs → code → docs loop. **Local VS Code only.** Ends in working code, a verified checkpoint per item, and a closed loop (CLAUDE.md §9).

**This session is presentation only.** No data flow changes, no new reads, no derivation changes, no route or field. If you find yourself editing what is fetched or what is posted, stop — that was Step 1, or it is a decision nobody has taken.

**This is the session the screenshot is about.** The user's report was: *"when we didn't have the option of subfolders I selected the whole repo as backend, but there's no option to edit it or remove it."* The control exists — the root row has the same `<select>` every folder row has, and its "no label" option deletes the label. Four presentation defects together make it look like it doesn't exist. Fixing that perception is this session's actual goal; the item list below is how.

---

## Scope — two files

| File | What you touch |
|---|---|
| `agent_monitoring/frontend/src/pages/Product.tsx` | the parts tree's row rendering, controls and copy (`PartLabel`, `PartsTreeRow`, `ProductPartsTree`) |
| `agent_monitoring/frontend/src/index.css` | the `.parts-*` rules, including ~28 lines of dead ones |

Plus **one line** in `VisionSections.tsx` for P12 (see item 10) — nothing else in that file. **Do not** touch `understanding.ts`, `ReposSection.tsx`, any `.py`, or any API call.

**Source of truth:** `.audit-reports/product-tab-ux/2026-09-17-product-tab-and-connect-repo.md`, findings D7, D9 and P1–P12. It carries the file:line for each.

---

## Read before you write

1. `CLAUDE.md` §3 and §9.
2. The review report — D7 and the polish list P1–P12.
3. **ADR 0142** in full. It is the governing decision for this tree: breadth-first folders to depth 3, per-node confirmation, an honest empty state. Every item below has to still be true of it afterwards.
4. **ADR 0141 §1** — the tree's labels are *labels*. **Nothing here reaches indexing, `scan_root` or `build_map`.** The whole repository is always read whatever the tree says. Do not weaken or contradict that sentence in the copy.
5. `docs/status/frontend-ux.md`, the last two entries only, via the generated index.
6. The prior UI passes on this app so you match their language, not invent a third: the 2026-09-09 and 2026-09-10 entries (legibility pass, raw provider strings) and the 2026-09-16 P0 entry (`copy.ts::OPTION_LABEL`, badge semantics, `link-button` for secondary actions).

---

## What is already decided — do not re-open

- **The tree renders one top-level node per connected repo, folders nested by splitting `path`** — never by `depth === 1`/`depth === 2`. Keep it.
- **The three empty states** ("not read yet" / "we haven't captured this repository's folders yet" + re-read link / "no sub-folders to label") are the best-executed part of the page and are genuinely distinct. **Do not merge, restyle away or collapse them.**
- **A label is stored as one `parts` answer, not a row per part**, and "no label" is stored as the item simply being absent. Do not change the stored shape.
- **Per-node Confirm, not whole-tree confirm** (ADR 0142 VD5). Keep the granularity.
- **Repos are labelled by `remote_url` with credentials stripped.** Do not change `repoLabel` or `cleanRemoteUrl`.
- **Keyboard cost at 800 folders (P7) is out of scope** — it needs a roving-tabindex or skip-link decision nobody has taken. Do not start it. Do not regress what exists either: `PartsTreeRowWrapper` stops Tab propagation so the in-row `<select>` stays reachable, and that must keep working (ADR 0142 VD8, and U3 tasks/05 criterion 9).

---

## The items

### 1. D7 — the row stops overlapping the row below it `the only real bug here`

`.parts-row` sets `flex-wrap: wrap` inside a row react-arborist positions absolutely at a fixed `rowHeight = 30`. When content wraps — long nested path, plus chip, plus select, plus *Confirm* — the second line lands on top of the next row. Phone width is the guaranteed repro. The `"…wrap together on a narrow screen"` comment above the rule is inherited from the pre-U4 non-virtualized tree, where wrapping was safe.

**Do:** stop it wrapping (`nowrap` plus `min-width: 0` on the name so it truncates), or measure the row height. Pick one and say why.

**Criterion:** at 375px viewport width, with the deepest path in the tree, no row overlaps another. **Show it — this one needs a rendered check, not a reading.**

### 2. P1 — the chip and the select stop saying the same word twice

The root row reads `● backend` immediately followed by `[backend ▾]`. Two renderings of one value, side by side: the chip looks like the state, and the select looks like a duplicate rather than the way to change it. This is defect #2 of the four behind the user's report.

**Do:** the select is the control and carries the value. Show the chip **only** when the item is `auto`, where "suggested" is information the select does not carry.

### 3. P2 — the controls line up in one column

Eleven rows, eleven content-width dropdowns, each starting at a different x because the name before it is a different length at a different indent. That diagonal is most of why the screenshot reads as noisy.

**Do:** right-align the control into a single fixed column (`margin-left: auto`, fixed-width control). **Consider** revealing the select on hover/focus and for already-labelled rows only, so unlabelled folders read as content rather than as a form — **if you do, it must stay in the accessibility tree and reachable by keyboard at all times.** A control that only exists on hover is a regression, not a fix.

### 4. P4 — removing a label looks like removing a label

"no label" is the first `<option>` of a dropdown. That is the entire removal affordance, and it is defect #1 of the four behind the user's report.

**Do:** on a row that currently has a label, name the action for what it does — "Remove label", or a small clear control next to the chip. Keep the stored shape identical (removal = the item is absent).

### 5. P3 — an ancestor label says what it means for the folders under it

This is the user's actual confusion: the repo root is `backend` while `android` below it is `frontend`, and the UI takes no position on what that means. **It is not your job to invent the rule** — labels scope how the description is written (ADR 0141 §1) and nothing more.

**Do:** one hint on a labelled node with labelled descendants, saying plainly that folders below can carry their own label. **If you cannot say something true in one line, say nothing and raise it** — inventing precedence here would be a product decision in a presentation session.

### 6. P5 — the nested scrollbar

`treeHeight = Math.min(480, …)` puts a scroll box inside a page that already scrolls (visible in the user's screenshot). Raise the cap, or let small trees size to content. Keep a cap — at 800 folders an uncapped tree is worse.

### 7. P6 — the Confirm buttons get names

N identical `Confirm` buttons with no accessible name. The `<select>` beside each one already gets `aria-label={\`Label for ${nodeName}\`}`; the button gets nothing. One line: `aria-label={\`Confirm ${nodeName}\`}`.

### 8. P9 — delete the dead CSS

`.parts-tree`, `.parts-tree ul`, `.parts-tree summary`, `.parts-leaf`, `.parts-body` (`index.css:2459-2486`) are the pre-U4 `<details>` tree. **Verify with `grep` that no `.tsx` references them**, then delete. ~28 lines.

### 9. P8 — two tabs stop using the same shape for different numbers

Settings says *"1 of 3 connected"*; Product says *"1 of 3 repositories read"*. Different facts, near-identical phrasing, easy to misread as the same number. Make each say which it is. **Copy only** — do not change either computation, and do not recompute anything in the SPA (`repos_readiness` is server-side for exactly this reason).

### 10. P12 — `produced_by` stops being a raw string shown to a human

`VisionSections.tsx:212` prints the wire value — `authored:someone@example.com`, or the deriving agent's internal label — in a column headed "Produced by". The `isAuthored()` helper is eleven lines above and is used only for a `title` tooltip.

**Do:** two human words ("You" / "Written by us", or whatever matches the app's existing voice), raw value kept in the tooltip. **This one line only — leave the rest of `VisionSections.tsx` alone**; its Edit button is ADR 0144's follow-on and belongs to a different session.

### 11. P11 — the connect form closes after it succeeds

`showConnect` never resets in `handleConnected`, so the form stays expanded under the table it just added a row to. *(One line in `ReposSection.tsx` — the single exception to "don't touch that file". If it is not a one-liner, drop it and say so.)*

---

## Verify — external signal only

```bash
cd agent_monitoring/frontend
npx tsc --noEmit          # must exit 0
npx vitest run            # baseline: 8 files, 60 tests, all passing — must not regress
```

**`pytest` is not required** — no Python is touched. Say so rather than reporting a number you did not change.

**This session must be checked in a browser.** It is entirely visual; a reading-only verification proves nothing here. Use `/run`. At minimum: the tree at desktop width against the user's original screenshot, and **the tree at 375px for item 1**. Attach both. Also tab through the tree once and confirm the per-row `<select>` is still reachable — item 3 is the one most likely to break it.

If you cannot run it, **stop and say so before making item 1 and item 3's changes** — those two are the ones that can be made worse by a blind edit.

---

## Guardrails

- **K7 — do not add tests.** (The surface has none; that is a separate ask.)
- **K8 — no commits, pushes or PRs.** N18 — no branches.
- Nothing between `<!-- BEGIN/END GENERATED -->` markers.
- If an item would change what is fetched, stored or posted, it is out of scope — do the rest, name it, stop.

## Close the loop

1. Reconcile every doc section the `docs_sync` hook names.
2. **One** dated entry in `docs/status/frontend-ux.md` (stream `frontend-ux`).
3. `map/` rows only if a surface actually changed — it should not.
4. State plainly what you could not verify, especially anything you could not see rendered.
