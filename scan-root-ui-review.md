# Review — the "Where does your code live?" field (`scan_root`)

**Scope:** review only, no code changed. Written to be handed to a coding tool in review mode.
**Date:** 2026-09-15 session.
**Decision (user, after review): Option A — remove the UI field only; the AI scans the whole repo (as it always has). §6 is the implementation brief.**

---

## 1. The questions asked

1. Is the "Where does your code live?" field in the UI mandatory?
2. Does it read `src` as the default?
3. Why can't the system just read the whole repository and decide for itself?
4. Have we over-complicated this? (Proposal: after connecting a repo, show a dropdown of
   the root-level folders, with an **All** option at the top.)

## 2. Direct answers

**Is it mandatory?** No. The API treats it as optional: `POST /api/orgs/{id}/repos` accepts
`scan_root` or not (absent → the column's `'src'` default), and it is **not validated** —
any string is stored (`map/05-surface-map.md`, `POST /api/orgs/{org_id}/repos` row). The UI
merely always sends one because the form state is pre-filled with `"src"`
(`ConnectRepoForm.tsx:40,58` — `scanRoot.trim() || "src"`).

**Is `src` the default?** Yes, in three places: the DB column
(`NOT NULL DEFAULT 'src'`, migration `0052`), the connect form's initial state, and the
onboarding checklist's draft state (`OnboardingPanel.tsx:300`). The CLI flag
`agent-cli onboard --scan-root` also defaults to `"src"`.

**Does it control what gets read?** **No — this is the headline finding. It is a no-op.**
Indexing always covers the **whole checkout** regardless of what this field says:

- `agent_core/context/codebase_map_project.py::build_map` (lines 202–265) issues
  `MATCH (f:File) RETURN f.file_path` with **no filter on root**. The `root` argument is
  written into the output JSON as a metadata field only (line 254: `"root": root`).
- `RepoOnboarder._generate_map` (`onboarding.py:531–546`) passes `scan_root` through, and
  the code itself says so at `onboarding.py:361–366` ("G6, corrected: … `build_map` does
  not filter by it — indexing always covers the whole checkout").
- The map contract doc says it in one line: "This column is honest per-connection
  metadata, **not a scoping control**" (`map/04-data-contracts.md:1390–1395`).
- Even the UI's own comment admits it: `OnboardingPanel.tsx:365–368` — "scan_root is
  stored and shown to the admin **but does not currently scope what gets indexed**".

**Can't it just read whole files and decide for itself?** It already does exactly that.
The field changes nothing about what is read. The user's instinct ("let it read everything
and figure it out") describes the **actual current behavior**.

## 3. Why the field exists (history — it was a documented decision, not an accident)

- Original gap G6 claimed non-`src/` repos onboarded with empty maps because
  `--scan-root "src"` was hardcoded. Before shipping the fix, verification disproved the
  premise: fixture repos with code under `lib/` and `app/` (no `src/`) indexed correctly
  and fully. The dated correction is in
  `docs/status/agent-context.md:4986–5073` — literally titled *"G6 fix, corrected in the
  doing: the 0-file safety net is real, **scan-root filtering never existed**"*.
- The user of that session chose to keep the 0-file safety net plus an "honest metadata"
  column and drop the filtering claim. What shipped (G6 "Layer 2"): a `scan_root` column,
  an optional body field on the onboard/reindex routes, argv/local-command threading, and
  two UI inputs.

So the field is not drift — but the machinery built around it is disproportionate to a
value with zero effect (see §4).

## 4. Have we complicated it? Yes — and in one place it costs the user something real

Surface inventory for a field that does nothing:

| Surface | Where |
|---|---|
| DB column + Alembic migration | `repo_connections.scan_root`, migration `0052` (sqlite + postgres) |
| Connect-form text input | `ConnectRepoForm.tsx:160–184` |
| Checklist scan-root editor + **"Save and re-scan"** button | `OnboardingPanel.tsx:369–385` |
| API: create + onboard + reindex accept/persist it | `api/_app.py:1724, 1882–1883, 1912–1913` |
| Job argv + `local_onboard_command` threading | `api/_helpers.py:2566, 2609–2614` |
| Another hardcoded `"src"` ignoring the stored value | `agents/product_import.py:263` |

Two concrete costs:

1. **"Save and re-scan" performs a full re-index job to persist a value that has no
   effect** (`OnboardingPanel.tsx:380–384` → `handleStart(scanRootDraft)` → full onboard
   job). The admin pays minutes of indexing for a no-op.
2. **The connect-form copy implies a behavior that doesn't exist** — *"leave as 'src' if
   you're not sure"* suggests the choice matters and that `src` is the safe answer, when
   neither is true.

There is also a doc inconsistency to note: `map/01-feature-map.md:119` describes the field
neutrally as a setting, without carrying the "does not scope indexing" caveat that
`map/04` and `map/05` both carry.

## 5. Review of the proposed UX (dropdown of root folders + "All" at top)

The shape of the proposal is right; the sequencing is the issue.

**What's right about it**

- **"All" at the top would be the honest default** — it matches what the system actually
  does today (indexes everything).
- A dropdown of real folder names beats free text: no typos, no guessing what format is
  expected (`src`? `src/`? `/src`?).

**What doesn't work about it as-is**

- **The dropdown presupposes the field does something.** It doesn't (§2). Shipping the
  dropdown today is prettier UI over the same no-op — more complication, not less.
- **An ordering problem:** at connect time (`ConnectRepoForm`) the repository hasn't been
  cloned yet, so there is no folder list to show. Enumerating root folders would require
  either a pre-connect clone or a git tree API call per provider (only straightforward for
  hosted GitHub; local mode and the other three providers have no equivalent without a
  clone). Post-first-scan (in `OnboardingPanel`, where the map already exists) the folder
  list is available cheaply — the proposal fits there, not on the connect form.

**Three coherent end-states (pick one; do not mix)**

- **Option A — remove the field from the UI (smallest, recommended now).** Hide the
  connect-form input and the checklist editor (or move it behind an "Advanced" disclosure
  with honest copy). Keep the DB column as dormant metadata; nothing is lost today because
  the value has no effect. Reverses to Option B later without a migration.
- **Option B — make `scan_root` real first, then ship the dropdown.** Implement actual
  root scoping (filter `File` nodes in `build_map`, and decide indexer-side scoping too),
  default `"All"`, dropdown of top-level folders populated from the first scan. This is a
  behavior change with product weight: per-folder scoping overlaps with ADR 0067's stance
  that teams sharing a monorepo onboard it **twice into two isolated indexes** (per-folder
  scan roots are a rival answer to that same problem) — it needs an ADR before building.
- **Option C — drop the manual field entirely and auto-detect.** The checklist already has
  an auto-detect/interview pattern (`auto_detected` counts in `stepDetail`,
  `OnboardingPanel.tsx:189`). Let the first full scan run, show what was found, and only
  surface a correction control if the result looks wrong. Closest to the user's "let it
  decide for itself."

## 6. Implementation brief for the coding tool — Option A (decided 2026-09-15)

**The decision:** remove the two UI inputs. The backend stays exactly as it is — the system
already indexes the whole checkout and always has; `scan_root` becomes what it effectively
was: dormant per-connection metadata.

### Change 1 — `agent_monitoring/frontend/src/pages/Settings/ConnectRepoForm.tsx`

- Delete the state line `const [scanRoot, setScanRoot] = useState("src");` (~line 40).
- In `handleConnect`, delete `scan_root: scanRoot.trim() || "src",` from the
  `createRepoConnection` payload (~line 58) — **omit the key entirely** so the API applies
  its `'src'` column default; do not send an empty string.
- Delete the entire scan-root `settings-row` block, label included —
  *"Where does your code live? (a folder inside the repository …)"* (~lines 173–184).

### Change 2 — `agent_monitoring/frontend/src/pages/Settings/OnboardingPanel.tsx`

- Delete `const [scanRootDraft, setScanRootDraft] = useState(checklist?.scan_root ?? "src");`
  (~line 300) and its sync `useEffect` (~lines 302–304).
- Delete the G6-Layer-2 comment block plus the whole scan-root editor row — label, input,
  and the **"Save and re-scan"** button (~lines 365–385).

### Explicit non-goals — leave untouched

- `api.ts` / `types.ts`: `startOnboarding` / `reindexRepo` keep their optional `scanRoot`
  params; `scan_root` stays in the types. The API layer is untouched this change; optional
  params with no remaining caller are harmless. (A later cleanup may remove them — not now.)
- `handleStart(scanRoot?: string)` in `OnboardingPanel.tsx` — keep the signature; its only
  remaining caller (`SetUpButton`) already passes no argument.
- **Everything backend:** the `repo_connections.scan_root` column and migration `0052`,
  the `scan_root` body params on `POST /repos` / `/onboard` / `/reindex`
  (`api/_app.py:1724, 1882–1883, 1912–1913`), job argv + `local_onboard_command` threading
  (`api/_helpers.py:2566, 2609–2614`), `agent-cli --scan-root`, and
  `product_import.py:263`'s hardcoded `"src"`.
- The 0-file safety net (`onboarding.py:360–372`) — unrelated to scan-root, must survive.

### Docs to reconcile (the `docs_sync` hook will name these)

- `docs/constitution/product/map/01-feature-map.md` § F7b (~line 119): replace the
  scan-root-field sentence — the two UI inputs shipped as G6 Layer 2 (2026-09-15) and were
  removed from the UI the same day (user decision, Option A, per this review);
  `scan_root` remains a dormant metadata column, still accepted by the API bodies and CLI
  flag, scoping nothing.
- `docs/constitution/product/map/04-data-contracts.md` § `repo_connections` (~line 1384):
  update the *"plain-language 'where does your code live?' on the connect form / checklist"*
  phrase — the field is no longer on any form; keep the "honest metadata, not a scoping
  control" correction intact.
- **One** dated entry in `docs/status/frontend-ux.md` (the stream ledger — the only diary
  entry) recording: decision and rationale (field was a no-op; user chose Option A), UI
  surfaces removed, backend deliberately kept dormant.

### Verification (real signals, not self-report)

- `npm run build` in `agent_monitoring/frontend/` — exit 0. TypeScript is the guard: no
  dangling references to the deleted state.
- `grep -rn "scanRoot\|scan_root" agent_monitoring/frontend/src/pages/Settings/` — **no
  hits in the two edited files**; hits in `api.ts` / `types.ts` are expected and fine.
- If the vitest suite is run, report the real count; no test changes expected (K7).

### Session guardrails

No commit/push unless asked (K8) · land on `main`, no branch (N18) · no new tests (K7) ·
one diary entry, in the `frontend-ux` ledger only — never also in an implementation log.

## 7. One-sentence verdict

Yes — we complicated it: the field was built as the UI for a scoping control that was never
implemented and is now admitted in three separate places to do nothing; the decided fix
(Option A) removes the UI and lets the system keep doing what the user asked for all along —
read everything and decide for itself — while the dormant column stays available if a real
scoping control (Option B, ADR required) is ever wanted.
