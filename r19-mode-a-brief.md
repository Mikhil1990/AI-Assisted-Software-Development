# Mode A decision brief — unit R19 (ADR 0149's three deferred items) + section capture

**Hand this file to the coding tool as the session prompt.** This is a **Mode A — Decision &
Task Synthesis** session (CLAUDE.md §2.2, docs lane, stream `deployment`). It ends at ADRs, a
spec plan and task files — **no implementation code**. If the room runs out, stop cleanly and
hand off; a decision session that rushes its last ADR is worse than one that stops.

**Two parts, strict order.** Part A (R19's three deferred decisions) must close fully before
Part B (section capture) opens. If any Part A decision is genuinely contested at the end of the
session, stop, hand off, and leave Part B for its own session — say so in the ledger entry.

---

## 0. Read before anything (in this order — do not skip)

1. `CLAUDE.md` — whole file; you are in §2.2 Mode A. Load `docs/constitution/product/guardrails.md`.
2. [ADR 0149](docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) **in full**, including §4 (persona-gated drafting, not yet enforced), §6, the attribution note, and the three deferred items — they are this session's worklist.
3. `docs/roadmap/unit-catalog.md` — the **R19 row** (its done-condition is the ADR's Removed/Changed lists, built and verified).
4. `deployment-model-workflow-audit-report.md` — especially F6 (no packet/approval write), F7 (the complete plugin→hosted surface, and the four missing reads), §3.3 (hosted→runtime: none), and the resolution block at the top.
5. `docs-workflow-review-report.md` and `docs-alignment-fix-brief.md` — the docs alignment already landed; do not redo it.
6. `docs/architecture/06-runtime-view.md` Scenarios B and H, and `docs/architecture/07-deployment-view.md`'s dated where-work-runs note — the current authored statement of both workflows.
7. The ADRs the decisions touch: 0015 (as amended), 0044, 0096 §7 (materialization), 0099–0104 (packets, admission, work request), 0107 (provenance), 0116 (class E — code generation stays on the coding tool), 0127/0128 (the GitHub App and its install callback).
8. Code truth, read narrowly: `agent_core/hosted_client.py` (the full endpoint list), `agent_core/pipeline.py::_model_b_installation_token` (the old separate GitHub App credential), `agent_monitoring/api/_helpers.py` (`WORK_KINDS`, the packet/approval helpers), `docs/architecture/07-deployment-view.md`'s GitHub App scope lines.

---

## 1. Already decided — closed, do not re-open, do not ask

These were settled by ADR 0149 and confirmed by the product owner afterwards. Your job is to build on them, never to relitigate:

- **There is no company mode and no per-repo execution mode.** Our servers do all repo reading and all non-code work, against a per-run clone. Code is written **only** by a developer's Claude Code, against their local checkout; the app never writes code and never queues a `build`.
- **Claude Code only submits.** Approving, signing, ratifying and sending back happen only in the app. Drafting is persona-gated (§4) — adding that check is R19 code work.
- **A repo must live on a git service (GitHub/GitLab/ADO/Bitbucket); read access is a condition of connecting.** This app is not for local-only projects — the owner confirmed this explicitly.
- **F12 — resolved by the owner:** our servers **never run a customer's build or test commands**. Customers keep their own CI/CD; we only read. The repo profile's staleness check ("run the commands") happens in the developer's own runtime/CI, never on ours. Record this resolution and update the "unsettled" marker in `docs/vision/future-activities.md` §D accordingly.
- **The nine work kinds** (`feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance · other`), the two-touchpoint cap (ADR 0094 §7), one-step-one-persona with first-action-wins (0149 §5), and proposals-open/workflows-gated (0149 §6) all stand.
- Attribution already works (`POST /api/tokens` mints a per-person token; every write stamps identity) — 0149's Consequences note. Don't re-decide the identity plumbing.

---

## 2. Part A — close R19's three deferred decisions

Interrogate **progressively, grounded in repository evidence** — no questionnaire dumps. For each
decision: name the options, say which you recommend and why, and record it where §2.2 says
(product-shape → new ADR, next free number; implementation-shape → the spec's Verified Decisions).
Open the session by telling the owner which of these you can close from existing evidence alone
and which genuinely need their answer.

### A1 — How Claude Code reads server-side context mid-task (0149 deferred item 1)

Audit F7 is the evidence base: today Claude Code can fetch only the digest-level reads via
`hosted_client.py`; it cannot get the repo profile, blocks/seams/consumers (`block_realizations`),
full baseline section text, or dossier sections. The audit sketched a read-only
`GET /api/runtime/context?repo_connection_id=`. Decide:

- What exactly the mid-task context read returns (profile? section text? block rows? dossier scope?), and at what grain — per repo, per dossier, per task.
- Freshness: is the fetched context pinned to the versions it was read at (so a plan is auditable against what the developer saw), or live?
- Whether this is one endpoint or a small family, and its auth scope (the existing PAT classes).

### A2 — The app ↔ plugin communication and submit contract (0149 deferred item 2)

Today there is no `POST /api/packets` and no approval-create call (audit F6) — a plan drafted in
Claude Code lands in a local SQLite the app never sees, and §4's "the result must reach the app"
is unenforceable. Decide, at minimum:

- The submit surface: what Claude Code can write (draft packets, plan submissions, task files), in what shape, with what idempotency — and that submits **never** approve or sign (0149 §4).
- How a developer learns a task is ready to build (the ADR's "tasks ready for me" idea — a pull request-shaped read, not a push? Decide.)
- How a question Claude Code cannot answer reaches the right persona in the app and the answer comes back (this must not become a second approval channel — route through the existing `planning_question` gate, ADR 0108, unless you can justify otherwise).
- The reject/send-back path: how the developer's Claude Code learns a submitted plan was sent back, and what it may do next (resubmit vs stop).

### A3 — GitHub App permission scope (0149 deferred item 3)

The installed app (`vyomgrid-sdlc`, ADR 0127) holds **metadata: read + contents: read** only; PR
comments go through a separate, older credential (`GITHUB_APP_ID`,
`pipeline.py::_model_b_installation_token`). Under 0149 §1 the server does this work for every
org. Decide:

- One app with widened scopes vs keeping the split as a recorded decision (the ADR demands one of the two — a leftover is not an option).
- If one app: the exact permission set (PR comments? issues? check runs?), the migration path for existing installations (per-connection installation ids, ADR 0127/0128's callback proof), and what happens to the old `GITHUB_APP_ID` path.
- The least-privilege check: every requested scope must name the feature that reads it.

### A4 — (implementation-shape, from R19's done-condition) where the persona-drafting check lives

ADR 0149 §4 says drafting becomes persona-gated and names today's gap (`agent-cli plan`/`level-2`
run for whoever invokes them). Decide the enforcement point(s) and the identity it checks against
(`org_personas` + the token identity; admin substitute per ADR 0045; §6's proposal exemption).
This likely lands as a Verified Decision + a task file, not a new ADR — your call per §2.2.

**Close Part A by:** writing the ADR(s) and the R19 spec plan under
`docs/constitution/specs/` (next free phase-d number; follow S9) with `tasks/` files in
dependency order, each with ⚠️ Before-you-start, Steps, and measurable Evaluation Criteria.
Flip the spec's Status line, update R19's unit-catalog row to point at the spec, and stop —
**do not implement.**

---

## 3. Part B — section capture: feeding the brain's gap sections from work history

**Only after Part A is fully closed.** Context: sections 01/03/12 draft from code+docs, 05 from
the block roster, 07 from cloud reads, 10/11 from dossier runs — but **02 Constraints, 04
Solution Strategy, 06 Runtime View, 08 Cross-cutting, 09 Architecture Decisions** have no
drafting agent, and dossiers today amend only 01/03/10/11/12, so work-history knowledge never
reaches them. The owner wants the capture that already fires at each work item's terminal state
(experience entries → per-kind wiki page 6, unit D18) to eventually feed these sections. Decide:

- **B1 — Section 09 from the customer's own decision records.** The docs mirror already uploads their `decisions/`/ADR-class folders. Decide whether a derivation pass over *their own written records* (never invented) may draft §09 `observed` rows, and what happens when their folder is empty or contradicted by the code.
- **B2 — Dossier amendments into the Architect's sections.** Whether a dossier may propose amendments to 02/04/08 (and 06), so a feature that changes a constraint proposes the §02 text and the accountable persona ratifies it. This touches the persona gate surface (`SECTION_ACCOUNTABLE_PERSONA` already enforces the architect mapping) — scope it against ADR 0094 §7's two-touchpoint cap and ADR 0100's conditional-gate rule.
- **B3 — Section 06's source.** Decide its honest evidence source or record it as deliberately deferred (an invented runtime view is worse than an absent one — the "thin true baseline" rule, spec-ontology :74).

Record Part B as its own ADR + unit row (it is a separate unit from R19 — give it its own
unit-catalog entry with done-conditions), or as a spec plan if the decisions close cleanly
enough to task-file. If only some of B1–B3 close, record what closed and hand off the rest.

---

## 4. Rules of engagement

- **Ask questions; don't guess.** For each decision, if repository evidence doesn't settle it, ask the owner — one decision at a time, with your recommendation attached. Ambiguity is a trigger to stop and ask (99-execution-enforcement).
- A decision already carried by an ADR is closed — reuse it, don't re-ask it (§2.2).
- ADRs are append-only: supersede, never edit. Do not touch ADR 0149's text.
- Docs layering law holds: decisions/ = why, product/ = who decides, architecture/ = how it works (link, don't inline status), roadmap/ = the unit rows.
- No new section content is authored in this session — you are deciding mechanisms and writing task files, not writing the brain's prose.
- No code, no tests (K7), no commit/push (K8), no branch (N18).
- Close the loop: one dated entry in `docs/status/deployment.md`; never hand-edit generated blocks; reconcile every section the `docs_sync` hook names.

## 5. Verification

- Every deferred item (A1–A3) ends in an ADR or a Verified Decisions row — name which, in the close-out. A deferred item left open must be named with the reason.
- The R19 spec plan exists with `tasks/` files whose Evaluation Criteria are measurable (named commands, expected output), and its Status line says decisions closed.
- R19's unit-catalog row links the spec; Part B's outputs have their own unit row or spec.
- The `future-activities.md` §D unsettled marker is updated to the F12 resolution, with the date.
- One dated ledger entry, stating: decisions closed (by id), decisions left open (by id, with why), where the next session starts.

## 6. Unverified / carry-over limits

Everything in `docs-workflow-review-report.md` §4 carries over. Additionally: the working tree
had unrelated uncommitted edits (`map/05-surface-map.md`, `Product.tsx`,
`packet_shape_review.py`) from another session — do not build on them, do not revert them, and
name them in the hand-off if they interfere with reading the current truth.
