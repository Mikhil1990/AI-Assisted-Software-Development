# Product tab + Settings → connect repo — UI/UX review

**Date:** 2026-09-17 · **Commit:** d7ff8eb (tree clean) · **Stream:** `frontend-ux` · **Lane:** review, analysis only — no code, docs or tests were edited.

**Scope reviewed:** `pages/Product.tsx` (1584), `pages/understanding.ts` (296), `pages/VisionSections.tsx` (248), the `copy.ts` strings those use, and — added by the user's own ask — `pages/Settings/ReposSection.tsx` (380) and `pages/Settings/ConnectRepoForm.tsx` (173), plus `index.css` §`.parts-*`.

**Signals gathered.** `npx vitest run` in `agent_monitoring/frontend/`: **8 files, 60 tests, all passed, 6.26 s.** Green — the findings below are not tangled up with breakage. But the suite covers `App`, `Nav`, `Approvals`, `Dossier`, `Help`, `CloudGrantCard`, `format`; **nothing in it touches `Product.tsx`, `understanding.ts`, `ReposSection` or `ConnectRepoForm`.** The "tests owed" note on specs 39–42 is accurate and unpaid. No Python was touched, so `pytest` was not re-run. The app was not launched in a browser — the user's screenshot of the parts tree is the only rendered evidence, and every visual claim below is either from it or from reading the CSS.

**Verdict:** the tab is not in good shape yet, but the damage is concentrated. The *model* is right — repos by `remote_url`, three genuinely distinct tree empty states, arc42 sections under human names, colour-never-alone in the stage strip. What is wrong is (a) a systematic honesty failure on failed fetches, (b) two one-way doors in Settings that a user cannot back out of, and (c) a parts tree whose controls are visually louder than its content.

---

## The user's own report, answered first

> *"when we didn't have option of subfolders I selected whole repo as backend but no option to edit it or remove it"*

**The control does exist.** The repo-root row carries the same `<select>` every folder row carries (`Product.tsx:330-370`, rendered for `kind === "repo"` and `kind === "folder"` alike), and choosing its first option — `no label` — deletes the item outright (`setRole`, `Product.tsx:566-582`: an empty role filters the item out of the posted list). The user's screenshot shows it: `Mikhil1990/personalAgent · ● backend · [backend ▾]`.

So this is not a missing feature. It is four presentation defects stacked on top of each other, and together they are indistinguishable from a missing feature:

1. The removal action is named **"no label"** and is the first `<option>` of a dropdown — not a *Remove* or *Clear* affordance (**P4**).
2. The row already shows a green `● backend` chip *and* a dropdown reading `backend`. The chip looks like the state; the dropdown looks like a duplicate of the state rather than the way to change it (**P1**).
3. Changing it gives **no confirmation and no error where you are looking** — a failure surfaces four cards above the tree, off-screen (**D8**).
4. Nothing anywhere says what a root label means now that the folders below it are labelled too. The screenshot has the repo root as `backend` while `android` is `frontend`; the UI takes no position on which wins (**P3**).

**The related one-way door is in Settings, and it is real:** `expected_repo_count` genuinely cannot be edited once set (**D2**). That is the shape of complaint the user described, and it *is* a dead end — see below.

---

## Defects, worst first

### D1 — A failed fetch on Product renders as a confident fact, not an error `HIGH`

**What a user sees:** "No open questions." · "No repository is connected yet." · a *Connect a repository* button on an org that has three repos connected · the whole "Your repos" card simply absent · "Architecture description" spinning forever.
**What they'd expect:** "We couldn't load this — retry."
**Where:** `Product.tsx` — eight swallowed rejections. The four that turn into a positive claim:

| Line | Call | What the user is told instead |
|---|---|---|
| ~1288 | `fetchProductQuestions(pid).catch(() => setQuestions([]))` | **"No open questions."** (`Product.tsx:869`) |
| ~1312 | `fetchRepoConnections(orgId).catch(() => undefined)` | **"No repository is connected yet."** + *Connect a repository* (`Product.tsx:673`, `understanding.ts:246`) |
| ~1289 | `fetchRuntimeConfig(orgId).catch(() => undefined)` | the **entire "Your repos" card vanishes** — `YourRepos` returns `null` on a null readiness (`Product.tsx:215`) |
| ~1299 | `ensureOrgProductProfile(orgId).catch(() => undefined)` | `productId` stays `null`, `baseline` stays `null` → **`<Loading/>` forever** (`Product.tsx:125`) |

The remaining four (`fetchApprovals → setApprovals([])`, `fetchOrgMembers`, `reloadRoster`'s two, `loadOnboarding`) degrade more quietly but still silently.
**This is the single biggest violation of ADR 0142's honest-empty-state standard on the page,** and it is why an empty parts tree is hard to diagnose: the page cannot tell you which of "empty", "loading" and "broken" it is in, because it deliberately discards the difference.
**Smallest fix:** one `error` state per panel, set in the `catch`, rendered by the panel that owns the read — `ErrorState` and the three-way `error ? … : !rows ? <Loading/> : …` pattern already exist in this very file (`ArchitectureDescription`, `Product.tsx:124-128`). SPA-only, no new field/route/migration.
**Confidence:** high — read directly, all four paths traced to their render.

### D2 — `expected_repo_count` can never be changed once set, and getting it wrong locks the tab `HIGH`

**What a user sees:** they answer "How many repositories make up your product?" with `3`, connect `1`, then discover the product is actually one repo. There is no field to correct it. Product's "Your repos" says *1 of 3 repositories read* permanently, and **"Questions for you" says "Questions start once every repository is read." forever** (`Product.tsx:865`).
**Where:** `ReposSection.tsx:353` — `declared === null ? <DeclareRepoCount …/> : <>…</>`. The form is rendered *only while the value is unset*. The lock is completed by `repos_readiness` (`_helpers.py:2291-2314`): `all_read` requires `connected >= declared` **and** `read >= declared`, so an over-declaration can never be satisfied by any amount of reading.
**Why this is cheap:** nothing is missing below the SPA. `PUT /api/orgs/{org_id}/expected-repo-count` exists and is admin-gated (`_app.py:644-661`), `set_org_expected_repo_count` is an **upsert** in both backends (`db_sqlite.py:1935`, `db_postgres.py:2965`), and `updateExpectedRepoCount` is already wired (`api.ts:272`). **This is purely a UI gate.** No K1 seam, no ADR, no migration.
**Smallest fix:** render the declared count as `3 repositories · Change`, revealing the same `DeclareRepoCount` form pre-filled. ~10 lines in `ReposSection.tsx`.
**Confidence:** high — route, store and client verified end to end.

### D3 — The repo-count form fails silently on invalid input `MEDIUM`

**What a user sees:** they type `1.5`, or `two`, or paste a space; *Save* is enabled; they click it; **nothing happens at all** — no error, no change, no spinner.
**Where:** `ReposSection.tsx` `handleSubmit` — `const n = Number(value); if (!Number.isInteger(n) || n < 1) return;`. A bare `return` before `setBusy`, before the request, before any message. The button's own `disabled` only checks `!value`.
**Smallest fix:** set a message instead of returning, or disable *Save* on the same predicate. Two lines.
**Confidence:** high.

### D4 — You are asked to sign an architecture section you cannot read from this page `HIGH`

**What a user sees:** a list reading `Introduction & goals · v3 · draft · [Ask for sign-off]`. Clicking it opens a ratification gate for a document whose text appears nowhere on the Product tab.
**Where:** `ArchitectureDescription`, `Product.tsx:130-165` — each row renders label, version, status badge, staleness badge and a button. There is no link, no disclosure, no excerpt. The reading surface exists (`fetchBaselineSection` / `VisionSections.tsx:75`), it is just not reachable from here.
**Why it matters beyond polish:** ADR 0035 makes the human signature the only thing that ratifies. Asking for that signature from a screen that shows only a version number is the exact problem [ADR 0113 / spec phase-b/37 "the signer sees what they sign"] was opened for — that spec is **not built**, and this is one of its symptoms landing on a shipped page.
**Smallest fix inside the guardrails:** a `<details>` per row that lazily calls the existing `fetchBaselineSection`, or a link to the existing section view. No new route. *The wider signer-visibility work stays phase-b/37's; this is just not hiding what already loads.*
**Confidence:** high for the absence; medium on whether the Inbox card compensates — the Inbox was out of scope and not read.

### D5 — The stage strip stalls with no button and no reason when a checklist fetch fails `MEDIUM`

**What a user sees:** *Scanned — in progress — "Not read yet"*, indefinitely, with no action offered and no error anywhere.
**Where:** `understanding.ts:142-146`. `neverRun` requires `c.checklist != null`. `loadOnboarding` (`Product.tsx:1320`) swallows its rejection, leaving `onboarding[r.id]` `undefined`. Such a repo lands in **none** of `succeeded` / `inFlight` / `failed` / `neverRun`, so `scannedState` falls through to `"current"` and `nextAction` falls through to `{kind: "none"}` (`understanding.ts:279`) — which renders nothing at all.
**Note:** this is also the honest first-paint state (nothing fetched yet), which is why it is invisible — the derivation cannot distinguish "not fetched yet" from "fetch failed", because the failure was discarded. Fixing **D1** for `loadOnboarding` fixes this too.
**Smallest fix:** carry the fetch failure into `onboarding` (or a sibling error map) and give the derivation a fifth bucket that renders a retry.
**Confidence:** medium-high — traced by reading; not reproduced against a failing server.

### D6 — Filtering the parts tree to nothing gives a blank box `MEDIUM`

**What a user sees:** they type the repo name (a natural thing to try, it is the first row) or make a typo in `Filter by folder path…`, and the tree goes completely empty with no explanation. Against ADR 0142's own standard, this reads as broken.
**Where:** `Product.tsx:706-709` — `searchMatch` returns true only for `node.data.kind === "folder"`, so repo rows and the three message leaves can never match, and there is no zero-result branch.
**Smallest fix:** render `No folders match "<term>"` when the filter is non-empty and nothing matched.
**Confidence:** high on the code; medium on exactly what react-arborist paints for zero matches (not rendered).

### D7 — `.parts-row` wraps inside a fixed-height virtualized row `MEDIUM`

**What a user sees:** at narrow width (or with a long nested path plus chip plus select plus *Confirm*) the row's content wraps to a second line inside a slot that is 30 px tall and absolutely positioned — so it **overlaps the row beneath it**.
**Where:** `index.css:2512-2519` sets `.parts-row { flex-wrap: wrap }`; `Product.tsx:661` sets `rowHeight = 30` and hands it to react-arborist, which positions every row by that constant. The comment at `index.css:2491` (`"…wrap together on a narrow screen"`) is inherited from the pre-U4 non-virtualized tree, where wrapping was safe.
**Smallest fix:** `flex-wrap: nowrap` plus `min-width: 0` on the name, or a measured row height. Phone width is the guaranteed repro.
**Confidence:** medium-high — mechanism certain, not seen rendered.

### D8 — An error from a parts-tree edit appears four cards above the tree `MEDIUM`

**What a user sees:** they change a label; every control on the page greys out for a moment; the value snaps back; nothing explains why.
**Where:** `actionError` renders directly under `PageHeader` (`Product.tsx:1490`), while the tree is the **fourth** card down and scrolls inside its own 480 px box. A 403 (member answering a settings-changing question), a 422, or a dropped connection lands entirely off-screen. There is also **no success feedback** of any kind on a label save, and `busy` greys the whole tree rather than the one row being saved.
**Smallest fix:** render the error inside the parts card (the pattern `QuestionCard` already uses — it keeps its own `error` and shows it locally, `Product.tsx:757`), and scope `busy` to the row.
**Confidence:** high.

### D11 — Answering questions changes nothing visible, and nothing on the page applies the answers `HIGH`

*(Raised by the user from use: "the question answering section was inactive, and a total disconnect between what was changing in the brain and the view.")*

**What a user sees:** they work through every question in "Questions for you", the queue empties — and no section changes, no version moves, nothing says the answers were used or when they will be. The brain they just fed does not visibly move.
**What's actually happening:** answering stores the answer and **enqueues nothing** (`_app.py:2887-2916` → `answer_product_question`; no job, no derivation). The answers *are* wired into drafting — since G4, every profile answer is passed whole into `product_import.py` → `baseline_deriver._product_input_document` — but that only runs when an understanding pass runs.
**And the only trigger for that pass is hidden behind a banner about something else.** `startUnderstanding` is reachable from exactly one control: the *Re-run understanding* button inside `CodeChangedBanner`, which renders only when `show={!!runtimeConfig?.code_changed_since_understood}` (`Product.tsx:1496`). That flag is computed purely from `last_reindexed_at > last_understood_at` (`_app.py:609-612`) — **it tracks code, never answers.** So:

> answer everything → no button exists → answers sit unapplied → the page never says so.

If code happens to have changed, a button does appear, but it is titled *"Code changed since we last understood your product"* and its body text explicitly says it is about re-reading code. Nothing connects it to the answers you just gave.
**This is the mechanical root of the "total disconnect".** The loop *input → brain → view* is implemented end to end in the backend and broken at both ends in the UI: you can't trigger it (this), and you can't see its output (D4, D12).
**Smallest fix inside the guardrails:** offer *Re-run understanding* to an admin unconditionally — as its own control on the parts/questions side, with copy naming what it will use ("uses your answers and the current code") — rather than only as a child of the code-changed banner. SPA-only; `POST /api/products/{id}/understanding` already exists and is admin-gated. **A truthful "your answers have changed since the last run" badge would need a stored `answers_changed_since_understood`-style flag — that is a new field on the runtime-config payload and a K1 seam; it needs its own ADR first.** Don't let a UI session invent it.
**Confidence:** high — route, flag computation and the single call site all read directly.

### D12 — There is no view of the brain, and the only view that exists is an editor labelled as something else `HIGH`

*(The user's second point, and the one that contradicts a remembered design decision.)*

**What a user sees:** on Product, the architecture description is a list of names, versions and badges — never any text (**D4**). The only route to the actual words is the link at the very bottom of the page, reading **"Product vision — for a product you haven't built yet"** (`Product.tsx:186`).
**Where that link goes:** `VisionSections.tsx`. That page renders **all twelve arc42 sections** from `SECTION_OWNERSHIP` — including the AI-derived §01 / §03 / §11 / §12 — each with an **Edit** button that opens a raw `<textarea>` over the derived text (`VisionSections.tsx:124-145`). Saving calls `POST /api/baseline/sections` on the cookie branch, which **stamps `produced_by = "authored:<email>"` and ignores anything the client sent** (ADR 0076 §1; `map/05-surface-map.md` line 93). The row stops being a derivation and becomes hand-authored, permanently, in one click.

So the only way to read what the platform learned about your product is a page that (a) announces itself as being for a product you have not built, and (b) invites you to overwrite the derivation by hand.

**On the remembered decision — "don't allow direct edit; give an input box the LLM uses to update the document":** that shape *is* the built design for the product's facts — ADR 0140's clarifying questions are exactly an input the LLM consumes to rewrite sections. **It was never applied to the sections themselves.** ADR 0076 deliberately decided that *vision* sections are hand-authored `baseline_sections` rows; what I can find no decision on is whether a section the agent **derived** should be hand-overwritable from that same table. As built, it is. So the user's memory is right about the intent and right that the surface went the other way — the two mechanisms simply coexist with no rule between them, and the hand-edit one is the discoverable one.
**Smallest fix inside the guardrails:** *reading* is free — surface the derived text on Product read-only (D4's fix), and re-label the vision link so it stops being the de-facto "view the brain" door. **Changing whether a derived section may be hand-overwritten, or adding an "instruct the model" input beside it, is a product-shape decision and needs an ADR** — it touches ADR 0076's authored/derived boundary, ADR 0048's input-gated drafting and ADR 0035's ratification. Do not settle it in a UI session.
**Confidence:** high on every mechanical claim; medium on the history — I searched the ADRs for a decision on hand-editing derived sections and found none, but absence of a hit is not proof it was never discussed.

### D13 — "Questions for you" is inactive behind one sentence that can mean five different things `MEDIUM`

**What a user sees:** *"Questions start once every repository is read."* — indefinitely, with no indication of which repository, or what to do.
**Where:** `Product.tsx:865`, gated on `!allRead`. That one sentence covers, indistinguishably:

1. genuinely gated by `all_read` — very often because the declared count is wrong and **cannot be corrected** (**D2**);
2. every repo read, but the understanding pass never ran, so no questions exist;
3. the pass ran and legitimately had no questions;
4. the pass **failed** — e.g. no model credentials, which raises *"LLM API key not found in environment or config files"* (`agent_core/cli/onboard.py:855-860`) and never reaches question generation;
5. the fetch failed, in which case you get the *other* misleading sentence, "No open questions." (**D1**).

This is the finding the user hit. Combined with D2 (can't fix the count) and D11 (answers apply to nothing), the whole middle of the tab is inert with no explanation available anywhere in the product.
**Smallest fix:** the SPA already has everything it needs to separate 1 from 2 — `repos.all_read` and `last_understood_at` are both on the runtime-config payload (`_app.py:626-628`). Say *"3 of 4 repositories read"* with a link, or *"read — we haven't worked out any questions yet; Re-run understanding"*. No new field.
**Confidence:** high on 1/2/3/5; medium on 4 — traced to the raise, not reproduced.

### D9 — *Expand all* / *Collapse all* are disabled while a label save is in flight `LOW`

`Product.tsx:687-693` — both buttons take `disabled={busy}`, and `busy` is the save flag. A pure view operation is blocked on a network write it has nothing to do with. One-word fix.

### D10 — The product name is a frozen copy of the org name, with no way to change it `MEDIUM`

**What a user sees:** the parts tree is headed **`mikhil.shetty@vyomgrid.com's Org`** (the user's screenshot). That is the product's name, and it is an email address.
**Where:** `Product.tsx:1514` passes `profile?.name`; `_helpers.py::_resolve_org_product_id` seeds it via `get_or_create_org_product_profile(name=org.name)` — **get-or-create**, so it is captured once at first touch. Renaming the org in Settings → Org (`OrgSection.tsx:28`) does **not** propagate, and nothing on Product offers a rename or points at where to.
**Smallest fix that stays inside the guardrails:** show where to change it (link to Settings → Org) *and* accept that the two can diverge — or treat "the product has its own name" as a product decision. **Changing the propagation rule, or adding a product-rename control, is a product-shape call and wants an ADR** (it decides whether product name and org name are one fact or two).
**Confidence:** high on the mechanism; the fix is the part that needs a decision.

---

## Polish — the "improve the UI in general" half

Mostly the parts tree, because that is where the screenshot shows the most noise per pixel.

- **P1 — The chip and the select say the same word twice.** `● backend` immediately followed by `[backend ▾]` (`Product.tsx:337-352`). Keep the select as the control and show the chip **only** when `auto` ("suggested"), where it carries information the select does not.
- **P2 — A content-width dropdown on every row at every indent is the ragged diagonal in the screenshot.** Eleven rows, eleven dropdowns, no two starting at the same x. Right-align the control into one fixed column (`margin-left: auto` + a fixed-width control), and consider revealing the select on hover/focus/for already-labelled rows only — keeping it permanently in the accessibility tree — so unlabelled folders read as content, not as a form.
- **P3 — Nothing says what an ancestor label means for its children.** This is the user's exact confusion. A labelled folder should say, in one hint, that folders below it can carry their own label, and offer *Clear* in place of hunting for "no label".
- **P4 — Rename "no label" to "Remove label"** on rows that currently have one, or add a small `×`. Removal is currently the least discoverable thing on the page.
- **P5 — Nested scroll.** `treeHeight = Math.min(480, …)` (`Product.tsx:662`) puts a scrollbar inside a page that already scrolls (visible in the screenshot). Raise the cap, or let small trees size to content.
- **P6 — N identical `Confirm` buttons with no accessible name** (`Product.tsx:360-364`). The select next to it gets `aria-label={\`Label for ${nodeName}\`}`; the button gets nothing. `aria-label={\`Confirm ${nodeName}\`}` — one line.
- **P7 — Keyboard cost.** `PartsTreeRowWrapper` (`Product.tsx:513-528`) correctly restores in-row tabbing, but that means ~2 tab stops per folder and, at ADR 0142's cap of 800, no way past the tree. A skip-link or a roving-tabindex pattern is the real answer; worth a decision, not a drive-by.
- **P8 — The same shape, two different numbers, two tabs.** Settings says *"1 of 3 connected"* (`ReposSection.tsx:359`); Product says *"1 of 3 repositories read"* (`Product.tsx:220`). Different facts, near-identical phrasing. Say which is which in both places.
- **P9 — Dead CSS.** `.parts-tree`, `.parts-tree ul`, `.parts-tree summary`, `.parts-leaf`, `.parts-body` (`index.css:2459-2486`) are the pre-U4 `<details>` tree. `grep` finds no `.tsx` reference. ~28 lines.
- **P10 — `EmptyState message="An admin sets this."`** (`ReposSection.tsx` `DeclareRepoCount`) — a member sees no repo count at all, and "this" names nothing.
- **P11 — `showConnect` never resets** after a successful connect (`ReposSection.tsx:handleConnected`), so the connect form stays expanded under the table it just added a row to.
- **P12 — `produced_by` is rendered raw to a human.** `VisionSections.tsx:212` prints the wire value in a column headed "Produced by" — `authored:someone@example.com`, or the deriving agent's internal label. The `isAuthored()` helper sits eleven lines above and is used only for a `title` tooltip. This is the same class as the `repo_connection_id`-as-"Repository" problem elsewhere: an internal string where a human-readable name belongs. Two words — "You" / "Written by us" — and keep the raw value in the tooltip.

---

## What is fine — reviewed, no finding

Said plainly so the next session does not re-audit it:

- **Repo identity.** `repoLabel` + `cleanRemoteUrl` (`Product.tsx:206-212`, `290-292`) — last two path segments, userinfo stripped. Correct, deliberate, and **the Product tab is clean of the raw-UUID anti-pattern** — every opaque id on this page is either hidden or mapped to a label first. (The known offenders are elsewhere; see below.)
- **The tree's three empty states** (`Product.tsx:608-650`) — "not read yet" / "we haven't captured this repository's folders yet" + a re-read link / "no sub-folders to label". They are genuinely distinguished from the *raw* checklist, not collapsed by a `?? []`, and they are honest. This is the best-executed part of the page.
- **§11 absent when no repo has incident write-ups** — no empty row, as designed.
- **arc42 numbers never stand alone.** `ARC42_SECTION_LABEL` (`copy.ts:74-87`) gives every section a human name; `01`/`05` never render bare.
- **The stage strip** carries an icon *and* the state in words (`STAGE_MARKER`, `Product.tsx:882-890`) — readable without colour, and `current` is a static marker, not a spinner.
- **Remove-repo flow** — inline two-step confirm naming the repo, with the "this clears everything learned from it" warning shown at the moment of the decision (`ReposSection.tsx:135-162`).
- **Disconnect actually cascades.** `delete_repo_connection` clears `doc_mirror_files`, block realizations, **the repo's items out of the `parts` answer**, and its questions, in one transaction (`db_sqlite.py:1543-1565`). No orphan label can linger invisibly. Checked because the tree only renders nodes for connected repos, which would have hidden any leak.
- **`ConnectRepoForm`** — provider-specific truth before the commit, the grant spelled out behind a `<details>`, revocation named. It reads well and I found nothing to fix in it beyond P11.

---

## Out of scope, seen in passing

- `api.ts::startOnboarding` / `reindexRepo` still accept a `scanRoot` param no caller passes — deliberately left by the 2026-09-15 `scan_root` session, noted here only so it is not rediscovered as a defect.
- `components/PacketContents.tsx:48` and `pages/Dossier.tsx:814` render a raw `repo_connection_id` to a human. Known, out of scope, unchanged.
- `fetchProductRealizations` / `ProductBlockRealization` remain unreferenced dead API surface in `api.ts`.
- **The whole U1–U4 surface has no test.** `npx vitest run` is 8 files / 60 tests, all green, none of them `Product.tsx`, `understanding.ts`, `ReposSection` or `ConnectRepoForm`. Specs 39–42 recorded their frontend run as owed; it is still owed, and the suite passing says nothing about this tab. **K7 — no tests were added.**

---

## What could not be verified

- **Nothing was opened in a browser.** Every visual claim other than the user's screenshot is read from CSS and JSX. D7 (row overlap) and D6 (blank filter result) in particular are *mechanisms traced*, not renders observed.
- **No failing server was simulated,** so D1 and D5 are traced by reading the `catch` handlers to their render, not reproduced.
- **The Inbox / Approvals card for a `section_ratification`** was not read (out of scope), so D4's severity assumes the Product tab is judged on its own — if the Inbox shows the full text, D4 is a navigation gap rather than a blind-signature one.
- **Multi-repo at 2 and 5 repos** was assessed by reading `data` construction (`Product.tsx:584-657`) — one top-level node per repo, per-node attribution via `nodeKey(repoUrl, path)`, so attribution is sound. The *readability* at 5 repos × 800 folders was not observed; P2 and P5 are the parts most likely to fail there.

---

## Ledger

| date | commit | area | verdict | findings | report |
|---|---|---|---|---|---|
| 2026-09-17 | d7ff8eb | `Product.tsx` — data loading / error paths | act | D1, D5, D8 | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `Product.tsx` — parts tree (U4) | act | D6, D7, D9, P1–P7, P9 | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `Product.tsx` — architecture description / sign-off hand-off | act | D4 | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | the answer → brain → view loop (questions, re-run trigger, section text) | **decide** | **D11, D12, D13** | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `Product.tsx` — stage strip, `YourRepos`, import, seams, vision | ok | P8 (copy only) | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `understanding.ts` — stage derivation | watch | D5 | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `VisionSections.tsx` — derived sections hand-overwritable | **decide** | D12, P12 | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `copy.ts` strings | ok | — | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `Settings/ReposSection.tsx` — declare repo count | act | D2, D3, P10, P11 | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | `Settings/ConnectRepoForm.tsx` | ok | — | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | product naming (`_resolve_org_product_id`) | decide | D10 (needs an ADR) | 2026-09-17-product-tab-and-connect-repo |
| 2026-09-17 | d7ff8eb | frontend test coverage of U1–U4 | watch | 0 tests, suite green at 60 | 2026-09-17-product-tab-and-connect-repo |

---

## Next steps

Nothing below was done; this is a proposal, not a plan of record. Ordered so the sessions that need no decision go first, and the one decision session is not blocked by them.

**Step 0 — a Mode A / `/product-change` decision session, before any of the code sessions. This is the one that matters.**
The loop *your answers → the brain → what you see* is implemented in the backend and broken at both ends in the UI (D11, D12, D13). Three questions, and none of them is a UI call:

1. **What applies a person's answers, and how do they know?** Today: nothing on the page, and no signal. The cheap half (always offer *Re-run understanding*) is SPA-only; a truthful "your answers are newer than the last run" badge is a **new stored field → K1 seam → ADR**.
2. **May a person hand-overwrite a section the agent derived?** As built, yes, from a page titled "for a product you haven't built yet", and it converts the row to `authored:` permanently. ADR 0076 decided this for *vision* sections; nothing decided it for derived ones. The user's remembered design — an input the model uses, not a textarea — is a live option here and, if chosen, supersedes part of ADR 0076's surface.
3. **Where does a person read the brain at all?** There is no read-only view of the derived text anywhere in the product. Whatever (2) decides, this is needed either way, and it overlaps ADR 0113 / spec phase-b/37 ("the signer sees what they sign"), which is decided but **not built** — check whether this simply *is* that spec before writing a new one.

**Step 1 — `/tech-change`, SPA-only, no decisions needed.** D1 + D5 + D8 (one per-panel error-state pattern, applied everywhere — the biggest single win), D2 + D3 (editable repo count; route and both store paths already support it), D13's "say which of the five states you're in", D11's cheap half (unconditional *Re-run understanding* for an admin), D6, D9.

**Step 2 — `/tech-change`, presentation only.** D7 (the wrap-in-a-fixed-row overlap), P1–P7, P9, P11, P12. This is the "improve the UI in general" pass, and it is the one the user's screenshot is about.

**Step 3 — build whatever Step 0 decided,** plus D4's full form and D10 (product naming) and P7 (keyboard cost at 800 folders), each of which wants its decision first.

**Not in any step, but owed:** there is still no test on this surface. That is how U1–U4 shipped with D1, D2 and D11 in them. Raise it as its own ask (K7 — don't let a session add them uninvited).
