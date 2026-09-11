# Task 01 — The shared renderers: markdown and unified diffs

**Spec:** [The signer sees what they sign](../spec-plan.md) · unit **S7** · session **1 of 3** (alone)
**Migration:** none. There is no migration, no new route and no backend change anywhere in this spec.
If you reach for `alembic revision`, a new `@app.get`/`@app.post`, or any file under
`agent_monitoring/api/`, `agent_monitoring/db*.py` or `agent_core/`, stop and report it (VD1).

## ⚠️ Before you start

- **This task adds two frontend dependencies, and that is decided (VD2).** `react-markdown` +
  `remark-gfm`, exact-pinned. Not a hand-rolled parser, not a port of
  `vscode_extension/src/markdown.ts`: that renderer handles no tables, and the baseline prompts for
  §03, §10 and §12 (`agent_core/prompts/baseline/{03,10,12}/system.md`) ask the model for tables —
  the documents personas ratify. Diffs are **in-house** (VD3); `react-diff-viewer` and its forks take
  old/new texts, and everything we hold is already a unified diff.
- **Raw HTML is never rendered** ([ADR 0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §3).
  No `rehype-raw`, no `dangerouslySetInnerHTML`. A `customer_upload` packet is untrusted input, and
  an agent's output is not a trusted template (Review Note 3).
- **JSON stays JSON** (VD4). A `JSON.stringify(...)` block is not prose; do not feed it to the
  markdown component.
- **Read before writing:** ADR 0113 §2–§4; the spec's **VD1–VD4, VD10** and **Review Notes 1–4, 6**;
  `src/components/ui.tsx` (the A6 primitives — `Disclosure`, `Card`, `Chip`; `Disclosure`'s `open`
  is a constant or data-derived, **never** viewer-derived, ADR 0018/0037); `src/index.css`'s
  `--space-*` / `--text-*` / `--radius-*` scale; the `frontend-ux` ledger's 2026-09-10 A6 entry
  (**no new inline `style={{}}`** — A6 is migrating them out).
- **Current `<pre className="report">` sites, verified 2026-09-11 — re-check the line numbers:**

  | Site | Holds | Becomes |
  |---|---|---|
  | `Approvals.tsx:269` | reliability narrative (`audit_report_narrative`, LLM prose) | `<Markdown>` |
  | `Approvals.tsx:284` | section `prose_diff` (unified diff) | `<UnifiedDiff>` |
  | `Approvals.tsx:318` | `code_correction_patch` `patch` (unified diff) | `<UnifiedDiff>` |
  | `Approvals.tsx:326` | `feature_spec_build` `spec_markdown` | `<Markdown>` |
  | `Approvals.tsx:331` | `task_file_content` (markdown) | `<Markdown>` |
  | `Approvals.tsx:378` | `seam_change` `proposed_change` — `JSON.stringify` | **stays `<pre>`** |
  | `Approvals.tsx:431` | a human's recorded `planning_question` answer | **stays** (human text, not agent markdown) |
  | `SessionDetail.tsx:129`, `RunDetail.tsx:127/135`, `FileSessionHistory.tsx:56` | **classify at task start** by what the value is | markdown → `<Markdown>`; diff → `<UnifiedDiff>`; JSON / log → stays |

## Steps

1. **Record the baselines before the first edit**, all from `agent_monitoring/frontend/` except
   pytest: `uv sync --extra dev --extra monitoring && uv run pytest` (653 passed, 12 skipped at
   2026-09-10); `npx vitest run` (47 passed, 7 files at 2026-09-10); `npx tsc --noEmit`;
   `npm run build` (note the gzip size of the main JS chunk); `npm run test:visual` (passes against the
   committed snapshots); `grep -rn "dangerouslySetInnerHTML" src --include=*.tsx | wc -l`. If any
   differs from the recorded value, say so before starting.
2. **Install:** `npm install --save-exact react-markdown remark-gfm`. Nothing else. Both versions land
   in `dependencies` with no `^`/`~`, and `package-lock.json` is committed with them.
3. **`src/components/Markdown.tsx`** — the one markdown renderer. `react-markdown` with
   `remarkPlugins={[remarkGfm]}` and `skipHtml`; an `a` override adding `target="_blank"
   rel="noopener noreferrer"`; an `img` override that renders a **link** to the image URL with its alt
   text rather than an `<img>` (VD2 — agent or customer text never makes the viewer's browser fetch a
   third-party resource). Output wrapped in a `div.md`. Styles for `.md` headings, lists, tables and
   code go in `src/index.css`, on the existing scale tokens.
4. **`src/components/UnifiedDiff.tsx`** — a pure parse of a unified-diff string into files (on
   `diff --git` or a `--- `/`+++ ` header pair) and lines classed `diff-add` / `diff-del` /
   `diff-hunk` / `diff-ctx`. Each file is a `Disclosure` whose summary is the path and its `+n −n`
   counts; **all files open when the diff has three or fewer, all closed otherwise** — data-derived,
   identical for every viewer. **Input it cannot parse falls back to a plain `<pre className="report">`
   of the raw text; it never throws.** No syntax colouring, no side-by-side (VD3).
5. **Swap the sites** per the table above. Every `<pre className="report">` left afterwards holds
   JSON, a log, or human-typed text.
6. **Extend the visual story's fixtures** (`src/test/visual/story.tsx` — its input, not a new test):
   give `a4`'s `spec_markdown` a heading, a list and a two-row table shaped like a §12 glossary; give
   `a2`'s `patch` two files. Then run `npm run test:visual`, **look at the failing screenshots**,
   confirm that only the cards whose rendering changed differ, and re-baseline with
   `npm run test:visual -- --update-snapshots`.
7. **Close the loop** — [ADR 0066](../../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md):
   `docs/constitution/product/map/05-surface-map.md` § Web UI (the design-system slab gains the two
   shared components; each card slab whose rendering changed says so), every section the `docs_sync`
   hook names, and **one** entry in `docs/status/phase-b-implementation-log.md` naming stream
   `frontend-ux`. Not the `frontend-ux` ledger as well.

## Evaluation Criteria

1. **Pinned, and only these two.** Paste
   `node -e "const d=require('./package.json').dependencies;console.log(d['react-markdown'],d['remark-gfm'])"`
   — two versions, neither starting `^` or `~`. `git diff --stat -- package.json` shows only the
   `dependencies` change. `grep -c "rehype-raw" package.json` ⇒ `0`.
2. **No HTML injection path.** The `dangerouslySetInnerHTML` count from step 1 is unchanged. Then,
   in a **throwaway** jsdom harness deleted after use (K7 — the 2026-09-09 precedent), render
   `<Markdown>` with `<script>alert(1)</script>`, `<img src=x onerror=alert(1)>`,
   `[x](javascript:alert(1))` and `![logo](https://example.invalid/t.png)`. Paste the DOM: **zero**
   `<script>`, **zero** `<img>`, no `href` starting `javascript:`, and the image rendered as a link.
   Delete the harness; `npx vitest run` is back to the baseline count.
3. **Tables render.** The story's `a4` card renders a `<table>` with the fixture's row count. Paste
   the element (Playwright `page.locator(...).innerHTML()` or the harness).
4. **Diffs parse, and bad input degrades.** `a2`'s two-file patch renders **two** file sections with
   correct `+n −n` counts; a non-diff string passed to `<UnifiedDiff>` renders a `<pre>` and throws
   nothing. Paste both.
5. **Every remaining `report` block is legitimate.** Paste
   `grep -rn 'className="report"' src --include=*.tsx | grep -v '\.test\.'` with each line labelled
   JSON / log / human text. **Zero** markdown or diff sites remain.
6. **No viewer-derived default.** `grep -n "open=" src/components/UnifiedDiff.tsx src/components/Markdown.tsx`
   — every expression is a constant or derived from the diff itself; none reads identity, role or
   persona (VD10).
7. **Frontend signals.** `npx tsc --noEmit` clean; `npx vitest run` equals the baseline and
   `git diff --stat -- 'src/**/*.test.tsx'` is empty (no test edited or added); `npm run build` exits
   `0` — report the main chunk's gzip size before and after (a number, no threshold).
8. **Visual.** Before re-baselining, paste the `npm run test:visual` failure list — only cards whose
   rendering this task changed. After `--update-snapshots`, it passes.
9. **Nothing outside the SPA moved.** `git diff --stat -- '*.py' agent_monitoring/api agent_core` ⇒
   empty; `uv run pytest` equals the baseline.
