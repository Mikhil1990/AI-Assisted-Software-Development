# Step 3 — the derivation is protected, and a person can read it (session prompt)

**Session declaration:** stream `frontend-ux`. Code lane — this is `/tech-change`, so run that skill and follow its docs → code → docs loop. **Local VS Code only.** Ends in working code, a verified checkpoint per item, and a closed loop (CLAUDE.md §9).

**This session touches Python.** Unlike Steps 1 and 2 it changes an API route's behaviour, so `uv run pytest` is mandatory and a `map/` contract row must be updated.

---

## What this session is

The review's Step 3 was written as *"build whatever Step 0 decided, plus D4, D10, P7."* Read literally that is not one session, because **two of those three are not decided yet.** The honest split:

| Item | State | This session |
|---|---|---|
| ADR 0144 §1 — the `409` guard | **Decided** (ADR 0144, accepted 2026-09-17) | **Build it** |
| `VisionSections.tsx`'s Edit button, once the guard exists | **Decided** — named as a consequence in ADR 0144's own Consequences | **Build it** |
| Step 0 decision 3 — read the brain outside of signing = **D4** | **Decided** | **Build it** |
| Step 0 decision 1 — the re-run trigger | **Already built in Step 1** | Nothing — do not rebuild |
| **D10** — product name is a frozen copy of the org name | **Undecided.** Step 0 left it "open, undecided, unclaimed" | **Raise, do not build** |
| **P7** — keyboard cost at 800 folders | **Undecided** — needs a roving-tabindex / skip-link call | **Raise, do not build** |

So: three things to build, two to raise. See the last section for how to raise them properly rather than silently dropping them.

---

## Before you touch anything — the tree is dirty

At the time of writing the working tree carries **uncommitted work from Steps 1 and 2** (`Product.tsx`, `understanding.ts`, `ReposSection.tsx`, `index.css`, `VisionSections.tsx`, `map/05-surface-map.md`, `docs/status/frontend-ux.md`, and the new ADR 0144). **Step 1 has a ledger entry; Step 2's code appears to be in the tree with no entry yet** — check before you start, and if Step 2 is genuinely unreconciled, say so rather than absorbing it into your own entry.

**Leave all of it alone.** Do not revert, do not stash (`git stash` is banned in this tree), do not commit (K8). `VisionSections.tsx` in particular already carries a P12 change — build on it, don't overwrite it.

---

## Read before you write

1. **`docs/decisions/0144-a-derived-baseline-section-cannot-be-hand-overwritten-only-re-derived-or-instructed.md` in full.** It is the whole basis of items 1 and 2, including its VD1–VD3. Note VD3: **the instruction-input mechanism is explicitly deferred and is not built here.**
2. **ADR 0076** — the vision-founding case the guard must not break, and the decision 0144 supersedes *in part*.
3. ADR 0048 (input-gated drafting) and ADR 0035 (only humans ratify) — the two the guard is consistent with.
4. `CLAUDE.md` §3 (guardrails) and §9 (session close).
5. `docs/status/frontend-ux.md`, the **2026-09-17 Step 0 and Step 1 entries only**, via the generated index. Step 0's correction matters: **ADR 0113 / spec phase-b/37 is built** — `Approvals.tsx` already shows a section's text at the moment of signing. What is missing is reading it when nothing is pending, which is what item 3 adds. Do not rebuild what phase-b/37 shipped.
6. `docs/constitution/product/map/05-surface-map.md` — the `POST /api/baseline/sections` row. It documents today's unconditional `authored:` stamp; you are changing that row.

---

## The three items, in this order

Verify each before starting the next. Item 1 is the one with real blast radius.

### 1. ADR 0144 §1 — `POST /api/baseline/sections` refuses a hand-write over a derived row

**Today** (`agent_monitoring/api/_app.py:2429`, `api_ingest_baseline_section`): a cookie-authenticated call unconditionally sets `produced_by = f"authored:{identity.email}"` and nulls `input_digest`. It never looks at what the stored row already held, so saving a derived section's edit box converts that row to hand-authored, permanently and silently.

**Build:** before ingesting, read the row that exists for this product and section. If it exists and its `produced_by` is **neither empty nor `authored:*`**, reject with **`409`** and a message naming the two real paths — re-run understanding, or (future) an instruction the model uses. Keyed on the existing `produced_by` prefix; **no new column, no migration** (ADR 0144 VD1).

You have what you need: `db.get_baseline_section(conn, org_id, product_id, arc42_section)` is already used by `api_get_product_baseline_section` (`_app.py:2644`), and `_helpers.py::ingest_baseline_section` already resolves the product from `repo_connection_id` — reuse that resolution, do not write a second one.

> ### ⚠️ The mistake that breaks the product
>
> **The guard applies to `identity.auth_source == "cookie"` and nothing else.** The PAT/bearer path is the runtime reporting a real derivation — it is how **every derived section is ever written**. If the guard leaks onto the bearer branch, the next understanding pass cannot write its own output and the whole drafting loop dies silently. Put the check inside the existing `if identity.auth_source == "cookie":` block, not before it, and prove the bearer path still writes.

**Also do not break ADR 0076's founding case** (VD2): a section with **no row yet**, or a row whose `produced_by` is empty, or one already `authored:*`, must keep working exactly as built. That is three distinct passing cases, not one.

**Criteria — all four, with real output:**
- a cookie write over a row whose `produced_by` is an agent label → **409**, message names both paths;
- a cookie write to a section with **no row** → **201** and `produced_by` becomes `authored:<email>`;
- a cookie write over a row already `authored:*` → **201**, unchanged behaviour;
- a **bearer/PAT** write over a derived row → **201**, content-hash idempotency intact.

### 2. `VisionSections.tsx` stops offering an edit it will be refused

ADR 0144's own Consequences name this: *"`VisionSections.tsx`'s Edit button, as built, needs its own follow-on fix once the API returns 409 for derived rows — today it would show a raw failed-save with no explanation. That is a UI task, not a further decision."*

**Build:** on a row whose `produced_by` is a derived label, do not offer the raw textarea as if it will work. Say what the two real paths are and point at them. Keep **Author** working untouched for a section with no row (ADR 0076's case), and keep **Edit** working for a row already `authored:*`. Handle a `409` gracefully anyway — a row can become derived between page load and save.

**Also re-label the page's entry point.** Step 0 decision 3: *"for a product you haven't built yet"* is misleading once a general read view exists. That string is the link text on Product (`ProductVisionLinks`) and the `PageHeader` description on `VisionSections` itself. Say what the page is for now.

**Criteria:** a derived section offers no raw overwrite and names both paths; an unfounded section still authors; an authored section still edits; a forced 409 renders a readable message, not a raw failure.

### 3. D4 / Step 0 decision 3 — read a section's text without being asked to sign it

**The gap:** on Product, `ArchitectureDescription` renders each section's name, version and badges and **never its text**. A person clicks *Ask for sign-off* on a document they cannot read from that page. Phase-b/37 closed the signing-time case; nothing closes the other 99% of the time.

**Build:** surface the derived text read-only on Product. **This needs no new route and no new API client function** — `fetchProductBaselineSection(productId, arc42Section)` already exists (`api.ts:443`) against `GET /api/products/{product_id}/baseline/{arc42_section}` (`_app.py:2634`), which returns the row plus its `text`. Product already holds `productId`.

**Constraints:**
- **Read-only.** No edit affordance anywhere in this view — that is the entire point of item 1.
- **Lazy.** Do not fetch twelve section bodies on page load; fetch on open.
- **Its own error and loading states**, following the pattern Step 1 established in this file. A failed fetch must not render as "this section is empty."
- Do not duplicate `VisionSections` — this is a reading surface on Product, not a second editor.

**Criteria:** a derived section's text is readable from Product without opening an approval; no control in that view can write; a failed body fetch shows an error, not emptiness.

---

## Verify — external signal only, per checkpoint

```bash
uv sync --extra dev --extra monitoring && uv run pytest
```

**Baseline: `1 failed, 668 passed, 12 skipped`.** The one failure is `tests/.../test_org_runtime_config.py::test_get_defaults_when_unconfigured` — **pre-existing unit U3 debt** (an exact-dict assertion that never gained four added fields). **Do not fix it (K7) and do not report it as a regression.** Report your real numbers either way; if that count moved for any other reason, say so before continuing.

```bash
cd agent_monitoring/frontend
npx tsc --noEmit          # must exit 0
npx vitest run            # baseline: 8 files, 60 tests, all passing — must not regress
```

**Exercise item 1's four cases against a running server**, not by reading. Curl or the SPA, either is fine — paste the status codes and bodies. A guard verified only by inspection is exactly how a bearer-path leak would ship.

**Open the app.** Use `/run`. See item 3's read view render real text, and item 2's derived-row branch. Step 1 was browser-verified; hold this to the same bar. If you cannot run it, name which criteria are unverified and why — do not let them pass silently.

---

## Guardrails

- **K7 — do not add tests.** This surface still has none, which is real debt, but adding them is the user's call. **Ask at the end.**
- **K8 — no commits, pushes or PRs.** **N18 — no branches**, work lands on `main`.
- **Both store backends stay in parity.** You should not need a store change at all — the guard is route-level. If you find yourself adding a function to `db_sqlite.py`, it goes in `db_postgres.py` too, and ask yourself first why the route can't do it.
- Nothing between `<!-- BEGIN/END GENERATED -->` markers.
- **ADR 0144 VD3 — the instruction-input mechanism is deferred.** Do not design storage or prompt wiring for it. Naming it in a message is the whole of your obligation.
- ADR 0144 is accepted; **a closed decision is not a choice.** Do not soften the 409 into a warning-and-proceed because it seems friendlier.

## Raise, do not build

Two items the review listed under Step 3 that **nobody has decided**. Do every part of this session that does not cross them, then raise each in one paragraph — the rule, the evidence, the smallest option you would recommend — and stop:

- **D10 — the product's name is a frozen snapshot of the org name.** `_resolve_org_product_id` seeds it via `get_or_create_org_product_profile(name=org.name)`, so renaming the org never propagates and the parts tree stays headed with whatever the org was first called (an email address, in the user's case). Whether product name and org name are one fact or two is a product-shape call → **ADR first** (K1).
- **P7 — keyboard cost in the parts tree.** ~2 tab stops per folder with no skip, against ADR 0142's cap of 800 folders. The fix is a roving-tabindex or skip-link pattern, and it must not regress ADR 0142 VD8 / U3 tasks/05 criterion 9 (the per-row `<select>` stays an ordinary focusable control). **Needs a decision before code.**

## Close the loop

1. Reconcile every doc section the `docs_sync` hook names — that list is the reconcile set, not a suggestion.
2. **`map/05-surface-map.md`'s `POST /api/baseline/sections` row must change.** It currently documents the unconditional cookie-session `authored:` stamp; after item 1 that is wrong. This is not optional — a route's behaviour changed, so the contract row changes (CLAUDE.md §3.1: if a change needed an ask, it needs a map edit).
3. **One** dated entry in `docs/status/frontend-ux.md` (stream `frontend-ux`). Not the implementation log, not `direction-wedge.md`.
4. No new ADR is needed for items 1–3 — ADR 0144 and the Step 0 entry already carry them. D10 and P7 each need one before they are built.
5. State plainly, to the user and in the ledger, anything you could not verify — especially any of item 1's four cases you did not exercise live.
