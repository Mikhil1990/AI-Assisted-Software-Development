---
name: ui-ux-review
description: Review the SPA's screens as a user meets them — honesty of empty/loading/error states, one-way doors and dead ends in flows, whether a signer sees what they sign, nav conformance to the four locations, legibility for non-technical personas, and whether the screen explains itself (content first, one primary action, no dead buttons, no text doing the layout's job) — always judged against this product's own decided standards (ADR 0142, ADR 0018/0163, ADR 0035/0113, ADR 0162), never a general UI/UX rubric. Periodic, not diff-driven — run weekly, after any change under agent_monitoring/frontend/src/, or whenever a user reports a UX gap. Analysis only — writes a report and a one-line-per-screen ledger to .audit-reports/, never edits code or docs. Use for "UI review", "UX review", "review this screen", "user-reported UX gap", "why is this screen confusing", "one-way door", "is this empty state honest", or as step 3 of the maintenance loop (weekly, or daily when `agent_monitoring/frontend/src/` changed).
---

# UI/UX review — the screen judged against the product's own decisions

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md) — rule 2
(analysis only), rule 11 (CONFIRMED / PLAUSIBLE) and rule 12 (**cap: one screen per run**, §0) bind
this run. Output is one report at `.audit-reports/ui-ux-review/<date>-<scope>.md` plus one appended
line per reviewed screen to `.audit-reports/ui-ux-review/ledger.md`. Applying a finding is a later
`/tech-change` session; a finding that needs a product decision is a later `/product-change` session.
Never this one.

**This is not a general UI/UX rubric.** It has no opinions about colour or taste, and it never proposes
new product scope. Presentation *is* in scope wherever [ADR 0162](../../../docs/decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
decided a standard for it — hierarchy, density, one primary action, content before controls. It asks one question per screen: **does this screen meet the standards this
product has already decided, and where does it quietly fail a person using it?** Every check below
traces to a closed decision or to a defect class this repo has already shipped and paid for. A UX
idea that would contradict a closed decision is not a finding against the screen — it is a
`/product-change` question, reported as such and dropped from this run's proposals. That is the
whole reason the review cannot drift the product's vision: the standards are the ADRs, not the
reviewer.

## 0. Scope

Default scope is **`since-last-review`**: `BASE` = the commit on the newest line of
`.audit-reports/ui-ux-review/ledger.md`; if absent or empty, fall back to the README's `today`. A
screen goes wrong by accumulation across unrelated diffs — an affordance removed here, a `.catch`
added there — so scoping by today's diff is usually wrong, the same reason `prompt-budget-review`
prefers `since-last-review`. The README's other scopes work unchanged; the natural explicit unit is
a screen: `path:agent_monitoring/frontend/src/pages/Product.tsx`.

```bash
tail -5 .audit-reports/ui-ux-review/ledger.md 2>/dev/null
git log -1 --format=%h -- agent_monitoring/frontend/src/
git diff --name-only $BASE -- agent_monitoring/frontend/src/ | head -20
```

A **screen** is one file under `agent_monitoring/frontend/src/pages/` (or a routed top-level
component) plus the components, helpers and copy under `src/components/`, `src/copy.ts` and
`src/api.ts` that it alone uses. Shared components get their own ledger line when they are the
subject of a finding. **Cap: one screen per run** (rule 12) — the 2026-09-17 ad-hoc Product-tab run
read ~2,600 lines across five files and that is a full session's worth of tracing. Name the rest
under *Left unexamined*, ranked so the next run starts at the worst.

## 1. Read the product's own standards before looking at the screen

These are the decisions the checks enforce. Read them first; cite them by ID in findings.

- [ADR 0142](../../../docs/decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  — the honest-empty-state standard: a screen must distinguish **empty** (a real, verified absence),
  **loading** (not yet fetched), and **broken** (a fetch failed) — and never render one as another.
- [ADR 0018](../../../docs/decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) —
  every user sees the same shell; the screen lives in one of its locations (Home is the landing
  location since [ADR 0163](../../../docs/decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)).
- [ADR 0162](../../../docs/decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
  — the six principles a screen is built against: content first, one primary action, no control
  that cannot work, at most one explanatory sentence per card, agents as visible actors,
  summaries before lists.
- [ADR 0035](../../../docs/decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
  — only a human decision ratifies; a signature is the product's unit of trust. With
  [ADR 0113](../../../docs/decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  — every approval card shows the artifact it asks a person to sign.
- **Persona legibility precedents** — the 2026-09-09 legibility passes
  (`docs/status/frontend-ux.md`, entries of that date): raw file paths and provider strings stay one
  click away from the card, never *in* it; copy speaks the persona's language; colour is never the
  only carrier of a state.
- **The shared states that already exist**: `components/ErrorState.tsx`, `components/Loading.tsx`,
  `components/EmptyState.tsx`, and the three-way `error ? … : !rows ? <Loading/> : …` pattern. A
  screen hand-rolling a state these cover is a finding; so is a screen using none of them where it
  needs all three.
- `docs/status/backend-ui.md` — what each surface ships today, so "this screen lacks X" is checked
  against what the product decided X should be before it is reported.

## 2. Checks

Run every check against the one screen in scope. Defects get ids — `D<n>` for a defect that fails a
decided standard or strands a user, `P<n>` for a presentation defect that makes a working control
unfindable or unreadable. Carry the ids into the ledger's `findings` column.

### A. Honesty of fetch failure paths — ADR 0142, high when found

Trace every fetch in the screen's load path (`src/api.ts` call sites, `useEffect`s, `load*`
functions). For each, answer: what does the user see when it rejects? A swallowed
`.catch(() => [])` / `.catch(() => undefined)` that then renders a confident claim — "No open
questions", "No repository is connected yet", a card that simply vanishes, a spinner that never
resolves — is the signature failure. The product-tab run (2026-09-17, `.audit-reports/product-tab-ux/2026-09-17-product-tab-and-connect-repo.md`,
D1) found eight on one screen; treat the pattern as live until traced otherwise. A fetch whose
failure is indistinguishable from its first-paint state is the same finding even when nothing
positive-looking renders.

### B. One-way doors and dead ends

Enumerate every piece of state the user can set on or through the screen (a declared count, a role
label, a connection, a config value). For each: is there a visible, reachable path to **change or
remove** it after it is set? A value rendered as permanent text with no edit affordance, or a form
that only renders while its value is unset, is the defect.

**Verify the backend before naming the fix.** A one-way door is a UI defect only if the backend
permits the correction — check the route (admin gate? `PUT`/`DELETE` present in `map/05-surface-map.md`?)
and the store function (upsert or insert-only?) end to end. If the API already allows it, the fix is
UI-only and cheap — say so with the file:line of route and store (the product-tab run's D2 was a
~10-line fix for exactly this reason). If the backend truly forbids correction, that is a
`/product-change` or spec finding, not a UI one — report it that way and stop.

### C. Signer sees what they sign — ADR 0035 + ADR 0113

Every approval, ratification, sign-off or confirmation affordance must render, or reach in one
click, the artifact being signed — the section text, the diff, the plan. A gate asking for a
signature while showing only a label, version number or status badge is a high finding, even when
the reading surface exists elsewhere in the app and is merely not reachable from here. Rendering
must never change what is signed (ADR 0113's own title) — a preview that transforms the artifact is
a finding too.

### D. Location and nav conformance — ADR 0018

The screen is one of the four locations; a task that conceptually belongs to a second location but
is only reachable from this one is a finding to report against *this* screen's discoverability, not
a proposal to add a fifth location or restructure the nav — nav changes are `phase-d/04`'s, decided.
Deep-linkable state (a detail view reachable only by click sequences from the top) is a `watch`.

### E. Persona legibility

For each card, empty state, error and label the screen renders to a non-technical persona:

- Raw identifiers where a name belongs — file paths, `remote_url`s, org/user ids, provider error
  strings shown as the message instead of behind a "raw output" affordance.
- Jargon the persona hasn't chosen (a non-DevOps persona reading "scan_root", "baseline section").
- Colour as the only carrier of a state (the stage strip's rule).
- Keyboard cost: tab stops per repeated row, no skip path past a large list — weighed against
  ADR 0142's own scale (hundreds of folders per node) rather than a generic WCAG count. A pattern
  that would need a decision (roving tabindex vs skip link) is raised as a `/product-change`
  question, not proposed here.

### F. Affordance visibility and cross-screen consistency

The subtlest class this repo has shipped: the control **exists** but a person cannot find it — a
removal action named "no label" as the first `<option>` of a dropdown, a chip that reads as the
state while the adjacent dropdown is the actual way to change it, a failure message rendered four
cards above where the user is looking. When a user report says "there is no way to X", first trace
whether the affordance exists (it usually does — the product-tab run answered its founding report
this way); the finding is then the presentation stack that makes it invisible, not a missing
feature. Also check the screen's parallel siblings (Settings sections, per-repo cards) carry
matching affordances for matching state.

### G. The screen explains itself — ADR 0162

For each card and page in scope, count and report:

- **Where the content sits.** Is the artifact or agent output the first thing, inline? Content
  reachable only through a *Read* link, a collapsed block or a JSON dump is a finding (principle 1).
- **Primary actions.** Exactly one visually primary control per card. Two or more equal-weight
  verbs, or an input that only one verb needs rendered open before that verb is chosen, is a
  finding (principle 2).
- **Dead controls.** Any button rendered in a state where the server will refuse it, or labelled
  for an effect it does not have (the *Approve & merge* on a section sign-off), is **high**
  (principle 3).
- **Explanatory sentences.** Count always-visible hint/consequence/disclaimer sentences per card.
  More than one is a finding. **The fix is never another sentence.** Propose a layout, a tooltip or
  a removal instead. Grep user-facing strings for internal words (principle 4).
- **Agent presence and summaries.** A list page with no summary at its top, or running work shown
  only as a table row, is a finding (principles 5–6).

A fix proposed from any check in this skill must not add always-visible text. That is how the
2026-09-18 Inbox card reached sixteen explanatory lines.

### H. Signals

```bash
cd agent_monitoring/frontend && npx vitest run 2>&1 | tail -5
grep -rln "<PageName>" src --include='*.test.tsx'   # which test files reach this screen
```

Report the real vitest tail, and name the test files that reach the screen in scope — zero is a
coverage note for `test-review`'s ledger, not a finding here (K7: never propose tests). State
explicitly whether the app was launched in a browser; if it was not, every visual claim is from
code-reading or a user-supplied screenshot, and the report says which. Do not launch one from this
skill — reproducing against a live server is a separate session's job.

## 3. What this never does

- **Propose a change of scope, vision or a closed decision.** "The screen should also show X" is
  out of scope unless X's absence fails a standard in §1; anything beyond that is a
  `/product-change` question, reported as a question. Never propose editing an ADR, a guardrail, or
  the nav model.
- Propose adding tests (K7) or dependencies (K2) — a missing test is a note for `test-review`.
- Report colour or taste as findings. Taste is not a standard; a decided one is — and ADR 0162's
  presentation principles are decided, so check G is not taste.

**Verdicts are the README's `ok` / `watch` / `act` only.** A finding whose fix needs a product
decision is still `act` — the lane (`/product-change`) goes in the finding text. (The ad-hoc
2026-09-17 `product-tab-ux` run used a `decide` verdict; read those rows as `act`.)

## 4. Ledger

Before picking scope, `tail -20 .audit-reports/ui-ux-review/ledger.md`. After writing the report,
append one line per screen reviewed. The seven columns, the append-only rule and the `ok`/`watch`/
`act` verdicts are specified once in [../README.md](../README.md) *The ledger* — here an **area is
a screen** (its page file's path), and `act` means at least one `D` or `P` finding.

**This ledger's pre-history is `.audit-reports/product-tab-ux/ledger.md`** — the ad-hoc 2026-09-17
Product-tab + connect-repo run that this skill was written from. Read both when ranking the backlog;
append only to this one. Never move, merge or rewrite the old folder.

The ledger is history, not a to-do list: a screen that comes back `act` run after run is carrying
defects nobody applies — say so in the report rather than re-listing them as new. A screen last seen
`ok` and unchanged since needs no second look.

## 5. Report

Write to `.audit-reports/ui-ux-review/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if needed;
never overwrite a prior report — suffix `-2`, `-3`) and print it to chat:

```
## ui-ux-review — YYYY-MM-DD — scope: <scope> — screen: <Page>
Signals: vitest <n passed/failed> · tests reaching this screen: <files, or none>
Standards loaded: <ADR ids from §1 that bore on this screen>

**The user's report, answered first** <when the run started from one — trace whether the affordance
exists before agreeing it is missing; the product-tab run's founding report is the pattern>

| # | Sev | Type (D/P) | Evidence (file:line) | What a user sees | What ADR 0142/0018/0035/0113/0162 requires | Smallest fix | Lane | CONFIRMED/PLAUSIBLE |
Watch (no failure scenario yet): <one line each>
Still open from earlier runs: <ids>
Left unexamined — screens ranked but not reviewed this run: <screen — why it is next> (rule 12)
Not verified: <what — why>  ← includes "app not launched in a browser" when true
Verdict: SOUND | ACT (D…/P…)

### Ledger lines appended
<the exact lines written to .audit-reports/ui-ux-review/ledger.md>

### Hand-off
would change: <files, once a follow-up /tech-change session applies this> · needs a decision:
<questions for /product-change> · open: <# by sev>
```

Severity: **high** — a person is misled by a confident lie (D1-class) or stranded by a dead end they
cannot back out of; **medium** — a signer signs blind, a control exists but is effectively
unfindable, a screen fails its ADR's shape in a way no user has yet reported; **low** — legibility
and consistency polish.
