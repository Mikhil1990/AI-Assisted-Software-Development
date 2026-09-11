# Spec Plan: The signer sees what they sign

**Unit:** S7 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux`
**Depends on:** nothing unbuilt. It renders data that units R7 (`cloud_change`), D1/D3
(`section_ratification` + delta), D10 (packets + Sign), D12 (verbs) and S4 (recommendations) already
store and already serve.
**Governing ADR:** [0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md). **Read it in full before writing anything — §2 and §3 are where a task will look like it may take a cheaper branch and may not.**
**Status:** `built` · 2026-09-11 · unit S7 · stream `frontend-ux` · pytest **653 passed, 12 skipped** (unchanged across all three task files; no new tests, K7). Three task files, one session each, **no migration, no new route, no backend or agent change anywhere in the spec** — `git diff --stat -- '*.py' agent_monitoring/api agent_core` against the commit before `tasks/01` is empty. [ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md); VD1–VD12 all verified. **`tasks/01`** (the shared renderers, `Markdown`/`UnifiedDiff`, the `<pre>` site swap) and **`tasks/02`** (the `cloud_change` card; `RecommendationsBlock` lifted onto every Inbox card) built 2026-09-11. **`tasks/03`** (this session) built 2026-09-11: `src/components/PacketContents.tsx` — a per-type field map mirroring `PACKET_TYPES`, rendered before every Sign control (`PacketInspector`) and on the dossier `feature_spec` gate (section 03, sharing one lifted `fetchPackets` request with `PacketInspector`); the `section_ratification` card now shows the section text (first ratification leads with it, a superseding gate keeps the delta lead with the text behind a closed disclosure, a version mismatch or a failed fetch is said plainly with the verbs left usable) via the existing product-baseline route, the product id resolved once per Inbox load through `ensureOrgProductProfile`. Closes the screen half of [hitl-decision-model.md](../../../../product/hitl-decision-model.md) rows 4 and 5 and row 11's card, drops `approval-model.md` rule 6's "not built" clause, and answers the `frontend-ux` ledger's B2. See [status/phase-b-implementation-log.md](../../../../status/phase-b-implementation-log.md) 2026-09-11 `tasks/03` entry.

---

## Start here

- **What this delivers, in one sentence:** every approval card and sign control shows the artifact it
  asks a person to sign — rendered as formatted prose or a readable diff, from data already stored —
  and S4's recommendations appear on every Inbox card.
- **What is genuinely absent today, verified 2026-09-11:**
  1. **The `cloud_change` card shows none of the proposal.** `POST /api/cloud-proposals`
     (`agent_monitoring/api/_app.py` ~2157) stores `{summary, proposal, pr_url,
     assignee_is_substitute}` in `patch_data`; `Approvals.tsx` has no branch for the type and
     `copy.ts` no title, so the SRE / Ops approver sees a default title and a PR link.
  2. **The packet Sign control shows a badge, not the packet.** `Dossier.tsx::PacketInspector`
     renders type · version · producer · status and a **Sign** button; the payload
     (`spec_markdown`, `cases`, `resources`) is on the client and never rendered.
  3. **A first `section_ratification` shows no text.** The card shows a delta only when a signed
     snapshot exists to diff against.
  4. **The dossier `feature_spec` gate shows no spec** (`Dossier.tsx::SectionRow`).
  5. **Every artifact that is shown goes through one `<pre className="report">`** — seven sites in
     `Approvals.tsx` alone — so specs, digests and narratives render as markdown source and diffs as
     uncoloured text. The baseline prompts for §03/§10/§12 ask for **tables**.
  6. **Recommendations render only on Dossier gates.** The GET route exists; the Inbox never calls it.
- **What is emphatically NOT absent, and must not be rebuilt:**
  - **The `ui_review` card already shows the change** (ADR 0110 Stage A, built 2026-09-09). Its
    screenshot Stage B stays unscheduled where ADR 0110 put it. This spec does not touch that card.
  - **The recommendations table, both routes and the SPA block exist** (S4, ADR 0062). This spec
    lifts and reuses the block; it adds no storage.
  - **The Sign control, the delta route and the verbs exist.** Nothing about what they send changes.
  - **A copy-to-clipboard control exists** — `src/components/ConnectCloud/CopyBlock.tsx`. Reuse it.
  - **The A6 primitives exist** (`src/components/ui.tsx`: `Disclosure`, `Card`, `Chip`, `Field`) and
    the size scale is in `src/index.css`. Use them; add no inline `style={{}}`.
- **Read before writing anything:** ADR 0113 in full;
  [ADR 0110](../../../../decisions/0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
  §2/§3 (evidence attaches; display is fail-open); [ADR 0062](../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md);
  [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
  (the same content and defaults for every member); [product-vision §6.1](../../../../vision/product-vision.md);
  this spec's **Review Notes**; the task file for the step you are on; the last two entries of
  [status/direction-wedge.md](../../../../status/direction-wedge.md); and the `frontend-ux` ledger's
  2026-09-10 A6 entry.
- **Three task files, one session each — no grouping, so the default rule holds: one task file, one
  session.** Each depends on the one before (`02` and `03` render through `01`'s components).

  | Task | Session ends with | Migration |
  |---|---|---|
  | [`01` — the shared renderers](tasks/01-markdown-and-diff-renderers.md) | `react-markdown` + `remark-gfm` exact-pinned; `Markdown` and `UnifiedDiff` components; every markdown / diff `<pre>` swapped; visual baseline re-taken after inspection | none |
  | [`02` — the `cloud_change` card + recommendations everywhere](tasks/02-cloud-change-card-and-recommendations.md) | the stored `ChangeProposal` on its card; `RecommendationsBlock` lifted and on every Inbox card; hitl row 11's card ✅ | none |
  | [`03` — packets, sections, the spec gate](tasks/03-packets-sections-and-the-spec-gate.md) | packet contents before every Sign; section text at a first ratification; the spec on the dossier `feature_spec` gate; hitl rows 4/5 screens ✅; **Status → `built`** | none |

- **Test baselines:** record before your first edit. Python: `uv sync --extra dev --extra monitoring
  && uv run pytest` — **653 passed, 12 skipped** (CLAUDE.md §8); no Python is touched anywhere in this
  spec, so it must not move. Frontend, from `agent_monitoring/frontend/`: `npx vitest run` — **47
  passed, 7 files** (2026-09-10); `npx tsc --noEmit`; `npm run build`; `npm run test:visual`. If yours
  differ, say so before starting rather than absorbing it.
- **No new tests** (K7). Extending `src/test/visual/story.tsx`'s fixtures — the existing visual
  harness's input — is in scope, as it was for A6. Throwaway harnesses are deleted after use.
- **Out of scope, named so a task does not drift into it:**
  - **A per-resource cloud plan** — add / change / destroy, before → after. That is unit **R18**:
    `ChangeProposal` has no per-resource structure and the inventory carries no "before" values.
  - **A plain-language summary layer or agent-proposed options** — unit **A7**, an agent-output change.
  - **ADR 0110 Stage B** (screenshots) and any change to the `ui_review` card.
  - **Syntax highlighting, side-by-side diffs, threaded or editable recommendations** (VD3, VD6).
  - **Which verbs a card offers** — `DecisionActions`' verb set is unchanged per type (`tasks/02`
    step 4 records one finding and changes nothing).
  - **The Platform Admin inbox, row 1's dedicated RICE screen**, and every gate's mechanism, routing
    and persona.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-markdown-and-diff-renderers.md) | the two dependencies, `Markdown`, `UnifiedDiff`, the site swap | none |
| [`02`](tasks/02-cloud-change-card-and-recommendations.md) | the `cloud_change` card; `RecommendationsBlock` shared and on every Inbox card | none |
| [`03`](tasks/03-packets-sections-and-the-spec-gate.md) | `PacketContents`; section text on `section_ratification`; the spec on the section-03 row; the Status flip | none |

---

## Existing system fit

Every artifact S7 renders is already stored and already readable by the SPA:

| Artifact | Stored in | Read through (existing) |
|---|---|---|
| Change proposal | `approvals.patch_data` (`cloud_change`) | `GET /api/approvals` |
| Packet payload | `packets.payload_json` | `GET /api/packets?subject_type=dossier&subject_id=…` (`fetchPackets`) |
| Section text | `baseline_sections.text` | `GET /api/products/{product_id}/baseline/{arc42_section}`, product id from `POST /api/orgs/{org_id}/product-profile` (idempotent, member-callable, already called by Settings) |
| Section delta | `approvals.section_text_snapshot` vs current | `GET /api/approvals/{id}/delta` |
| Recommendations | `recommendations` | `GET /api/approvals/{id}/recommendations` |

New SPA files: `components/Markdown.tsx`, `components/UnifiedDiff.tsx`,
`components/RecommendationsBlock.tsx` (a move, not new code), `components/PacketContents.tsx`. Each
has a second caller or replaces duplicated rendering — the >5-file smell does not apply to four
shared components serving eleven sites.

---

## Verified Decisions

All closed 2026-09-11 with the user, in session. **A task file states these; it never re-opens one as
a fork.**

| # | Decision |
|---|---|
| **VD1** | **S7 is rendering only — SPA only.** No migration, no new route, no `patch_data` key, no backend, agent or prompt change. Everything it shows is already stored and served (§ Existing system fit). A task that finds it needs a backend change has found a gap in this premise: **stop and report**, do not add the field. The heavier items became their own units: **R18** (per-resource cloud plan) and **A7** (plain-language layer + agent options) — placement decided with the user rather than one spec with a cheap and an expensive half, because the halves have different streams, different done-conditions and different evidence. |
| **VD2** | **Markdown renders through `react-markdown` + `remark-gfm`, exact-pinned** — two frontend dependencies, answering the `frontend-ux` ledger's B2. Tables are required: §03/§10/§12 are prompted as tables. `skipHtml` on; **no `rehype-raw`, no `dangerouslySetInnerHTML`**; links open in a new tab with `rel="noopener noreferrer"`; images render as **links**, never `<img>`, so agent or customer text never makes a viewer's browser fetch a third-party URL. **Rejected:** porting `vscode_extension/src/markdown.ts` (escape-first and safe, but no tables — a second home-grown parser with a table grammar bolted on); keeping `<pre>`. |
| **VD3** | **Diffs render through an in-house `UnifiedDiff`** — per-file sections with `+n −n` counts, line classes for added / removed / hunk / context, all files open at ≤ 3 files and closed above (data-derived, identical for every viewer), unparseable input falls back to `<pre>` and never throws. **No syntax highlighting, no side-by-side.** **Rejected:** `react-diff-viewer(-continued)` — it takes old/new texts while every diff we hold is already a unified-diff string, and it brings a CSS-in-JS runtime; a highlighter — a heavier dependency and a language-detection problem, for one persona's two gate types. |
| **VD4** | **JSON stays JSON.** A `JSON.stringify` block is never fed to `Markdown`; it stays a `<pre>`, behind a disclosure where it is secondary. |
| **VD5** | **The `cloud_change` card renders the stored `ChangeProposal` and nothing inferred:** summary lead, risk level + text, rationale, commands in the existing `CopyBlock`, the read-only checks, `iac_patch` as a diff, rollback, the recorded `verification`, the substitute-assignee marker, and the raw proposal behind a closed disclosure. The platform never runs a command ([ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)). No per-resource add/change/destroy view — that is R18. |
| **VD6** | **Commenting is S4's recommendations, surfaced on every Inbox card** — lifted to a shared component, fetched through the existing GET route, flat, posting only while pending (ADR 0062's `409`), any gate type. **No threading, replies, edits or post-resolution comments; the `planning_question` thread is not generalised** — it is an agent's question whose answer re-runs a producer, and a human comment has nothing to re-run ([ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §6). The Dossier keeps using its dossier-detail map — no extra request there. |
| **VD7** | **Packet contents render before every Sign control**, per type, from a field map mirroring `PACKET_TYPES`' required and optional fields. An empty list reads "none given"; `_`-prefixed keys and `shape_review` are left out of the contents view; the full raw payload sits behind a closed disclosure. `signPacket`'s request is unchanged. |
| **VD8** | **The `section_ratification` card shows the section text**, read through the existing product baseline route, with the product id resolved **once per Inbox load** via the idempotent `ensureOrgProductProfile` and only when such a card is present. A **first** ratification leads with the text; a **superseding** one keeps the delta as its lead and the text behind a closed disclosure ([product-vision §6.1](../../../../vision/product-vision.md)); a version that moved since the gate opened is said plainly; a failed read is said plainly and leaves the verbs usable (ADR 0113 §1). |
| **VD9** | **The dossier `feature_spec` gate (section 03) shows the spec** from the latest non-superseded `feature_spec` packet, through the same `PacketContents`; the Dossier page fetches packets **once** and shares them. |
| **VD10** | **One card for every viewer.** No rendering path or default reads the viewer's identity, role or persona; every `Disclosure` `open` is a constant or derived from the data ([ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)/[ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)). |
| **VD11** | **Rendering never changes what is signed** ([ADR 0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §2). No request body, resolve path or stored artifact changes; nothing is summarised or re-derived for display, and no model call sits between the artifact and the reader. |
| **VD12** | **Three task files, one session each**, in dependency order. `01` is alone because it is the dependency event and the visual re-baseline; `02` and `03` each touch `Dossier.tsx`/`Approvals.tsx` in different places and are verified separately. |

---

## Review Notes

**Read these now, not at review time.** Each is a regression that passes a naive reading of the
success criteria.

1. **"Make it render" is not a licence to change what is signed** (VD11). A task that trims a
   packet's payload, reformats a section's text before storing it, or adds a server-side "display"
   field has changed the signed object. Every change is in the SPA's read path.
2. **A disclosure whose default depends on the viewer is a one-line regression** (VD10) — `open={isAdmin}`,
   `open={canAct}`, `open={persona === …}`. The 2026-09-09 passes made every one a constant. Grep for
   it.
3. **"The spec has HTML in it, let's enable `rehype-raw`" is an XSS hole**, not a fix (VD2). A
   `customer_upload` packet's body is untrusted, and so is anything an agent echoed from a ticket.
   The criterion that proves it is `tasks/01` #2; it must be run, not reasoned about.
4. **Feeding JSON to `Markdown` looks like an upgrade and is a downgrade** (VD4) — a fenced blob
   becomes paragraphs and asterisks become emphasis.
5. **The `cloud_change` card must not invent structure** (VD5). Parsing `argv` into "resources" to
   produce an add/change/destroy list is R18 built on a guess.
6. **A6 is migrating inline styles out of these same files.** Add none. Do not migrate unrelated
   ones either — stay in scope, and if A6's session 3 (`Dossier.tsx`) has run since this spec was
   written, re-read the file before editing.
7. **If something is not reachable through an existing route, stop** (VD1). The section text looked
   unreachable until `ensureOrgProductProfile` + the product baseline route were found; the cheap
   branch was adding `text` to `patch_data`, which puts a second copy of the signed document on the
   approval row.
8. **Recommendations are advice, never a signature** (ADR 0062). The lifted component must not be
   styled like the resolver line, and a resolved card shows no add form.

---

## Constitutional alignment

- **Simplicity / repo fit.** No service, datastore, route, migration or agent change. Two
  dependencies, justified above against the in-repo alternative; everything else reuses an existing
  component, route or primitive (`CopyBlock`, `Disclosure`, the S4 block, the product baseline route).
- **Guardrails.** K2 applies to `pyproject.toml`; a frontend dependency is the same kind of
  install-surface decision and was taken explicitly (VD2). K7: no new tests. K8: nothing committed by
  a task without being asked. N10: no second markdown parser, no second copy control.
- **Product constitution.** ADR 0113 adds approval-model rule 6; hitl rows 4, 5 and 11 carry the
  scheduling note until `tasks/02`/`tasks/03` flip them.
