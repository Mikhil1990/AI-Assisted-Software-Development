# Spec Plan: Design ends with an evidence page — every brain and repo-docs statement the work touches, quoted, marked "not checked against code"

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U49** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0252](../../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §1, §10 ·
builds on [0217](../../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §3 (Analysis then Design), [0238](../../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) (the bundle),
[0113](../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) (the signer sees what they sign), [0122](../../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md), [0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (split, never cut silently), [0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md).
**Status:** `partial` · 2026-10-04 · unit U49 · decisions closed 2026-10-04 (read-back ✓ 2026-10-04) · both sessions built, uncommitted, no migration, no new test (`tasks/01` session A; `tasks/02` session B, SPA only, `npm run build` exit 0, criteria 1–6 verified on a local stack with Playwright). **Open:** the owner's demo (`tasks/02` criterion 7, waits for a deploy the owner asks for) and the full `uv run pytest` (owner runs it; baseline 691). **Not verified:** a real model's evidence reply and real run time against the 3600 s limit (stubs only), the saved packet through `submit_plan` → `/api/packets` end to end (the Design card was verified on seeded packets), Postgres.
**Request:** none — the ADR 0209 §1 exception (ADR 0252 §11). Owner's words: `~/.claude/plans/local-mode-a-discussion-summary-2026-10-04.md`.

First of four specs in order: **92 → [93](../93-local-claude-code-mode-a-and-the-build-record/spec-plan.md) → [94](../94-retire-the-web-apps-brain-claim-check/spec-plan.md) → [95](../95-the-close-writes-brain-cards-only-from-code-and-dates-each-check/spec-plan.md)**.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-the-design-run-writes-the-evidence-page.md) | none | a Design run's `feature_spec` packet carries `evidence` — quoted brain and repo-docs statements, each marked "not checked against code" |
| **B** | [`tasks/02`](tasks/02-the-design-card-shows-the-evidence-page.md) | none | the Design card shows the evidence page before the tech lead signs; map rows and help updated |

Order is strict: A → B. B renders what A stores.
**Test baseline:** 691 (CLAUDE.md §8). No new test (K7). Each session runs only the targeted existing tests its
task names, at the end. The full `uv run pytest` is the owner's.
**Deploy:** never without the owner's ask (K8).

---

## Problem

The Design run's inputs hold repo docs but no brain section 01–12 (`agent_core/cli/run_inputs.py:230-421` never
reads `bundle["product"]`). Its output is a spec plan and a task file
(`agent_core/agents/feature_planning.py:237-291`). Nothing lists which brain or repo-docs statements the work
relies on, so nothing downstream can test them against the code. Spec 93's local Mode A needs that list.

---

## Decisions Required Before Implementation

All closed 2026-10-04.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Design stays hosted; evidence is the end of the Design run~~ | ~~owner R1 → ADR 0252 §1~~ |
| ~~2~~ | ~~Where the evidence page lives~~ | ~~C1 → VD4~~ |
| ~~3~~ | ~~Which brain sections reach it~~ | ~~C3 → VD2~~ |
| ~~4~~ | ~~Requests already past Design~~ | ~~owner Q5 → ADR 0252 §10 (spec 93 VD6)~~ |

---

## Verified Decisions

**VD1 — when the page is written.** Only in the Design phase (`planning_phase == "design"` in
`agent_core/cli/plan_build.py`), only after a Format B reply parses (a spec plan exists). A Format A reply
(clarifying questions) writes no page. The all-in-one `full` phase and the Analysis phase write no page. The
Design model call itself is unchanged: same prompt, same inputs, same parse.

**VD2 — the evidence call's inputs.** A separate step after the Design reply:
- in every call: the Design `spec_markdown` and the task file;
- the sources: every brain section 01–12 with non-empty text from `bundle["product"]["sections"]`, then every
  repo-docs page (`page_key` + body) from `bundle["repo_docs"]`, in that order (sections by number, pages by
  `page_key`).

The sources are packed into calls of at most 20,000 source characters each (the reading-pass chunk size,
`agent_core/cli/run_inputs.py:184-201`). A source item is never cut, except one item that alone exceeds 20,000
characters; that one is split at line boundaries into consecutive parts. Every source is read; nothing is
left out. The number of calls is reported in the job output.

**VD3 — the evidence call's output and the verbatim rule.** Each call returns JSON
`[{"quote": "...", "source": "brain"|"repo_docs", "ref": "<section number>"|"<page_key>", "why": "<one line>"}]`.
The prompt asks for every statement in the given sources that the spec or task file relies on, contradicts, or
changes. Code keeps an item only when the whitespace-normalised `quote` is a substring of the whitespace-
normalised text of that `ref` (same normalising as `agent_core/close_proposals.py::_norm`). Items are de-duplicated
on (`ref`, normalised quote) and numbered `E1…En` in source order.
*Note 2026-10-04 (owner, agent-context stream; test-bed review):* items are now one per normalised quote. The same quote kept from another `(source, ref)` is listed in the first item's optional `also_in` (`[{"source", "ref"}]`, in source order); the item takes its earliest place. Repo-docs folder pages repeat code-written lines, so one statement used to appear up to three times. Nothing read changes (VD2, ADR 0244 §7). Reworded repeats are not merged — that needs a model's judgement.

**VD4 — where it lives.** A new optional key `evidence` in the `feature_spec` payload, added to
`feature_spec.optional_fields` (`agent_monitoring/packet_types.py:98-101`). No seventh packet type. Shape:
`{"status": "written"|"empty"|"failed", "items": [{"id", "quote", "source", "ref", "why", "check": "not checked against code"}], "calls": <int>, "error": <str, only when failed>}`. *2026-10-04:* an item may carry optional `also_in` (VD3 note); the card and the work file show it, and the close routes a `wrong` result to each place in it.
`empty` = every call succeeded with zero kept items. The key is never carried from the Analysis packet.
*Note 2026-10-05 ([ADR 0259](../../../../decisions/0259-the-evidence-page-keeps-every-good-batch-retries-a-failed-one-and-spends-the-design-runs-remaining-time.md)):* `status` gains `partial` (≥ 1 batch read, ≥ 1 failed or not read; items may be 0), and `failed` now means no batch was read. An optional `failed_batches: [{"batch", "of", "sources", "error"}]` is present on `partial` and `failed`; `error` stays one summary line.

**VD5 — failure never blocks.** If any evidence call raises (ADR 0122 empty/truncated reply, transport error),
`status` is `failed`, `items` is `[]`, and `error` names the call and the reason. The plan is still submitted and
the Design card still opens (ADR 0039). The job output prints the failure.
*Note 2026-10-05 (ADR 0259):* a failed call no longer discards the other batches. The step retries a failed batch once when ≥ 300 s are left, keeps every good batch, and lists the rest in `failed_batches`. Each evidence call waits `min(1200 s, time left before run start + 3,300 s)`; a batch is not started with < 120 s left. The step still never raises.

**VD6 — model.** The evidence call uses the existing agent key `feature_planning` (same class, model and
effort). No config change.

**VD7 — the manifest.** The run's `context_manifest` gains one row `evidence` with the item count, the call
count and the source characters read (`agent_core/cli/run_inputs.py::_row`).

**VD8 — prompt files.** New prompt pack `agent_core/prompts/evidence_page/` (`system.md`, `user.md`), loaded
the way `agent_core/prompts/close_proposals/` is loaded, with `prompt_version: 1`.

**VD9 — the card (session B).** `agent_monitoring/frontend/src/components/PacketContents.tsx` renders
`evidence` as a section titled "Evidence page — not checked against code". Each item shows its id, the quote,
its source ("Product brain §12" or "Repo docs: <page_key>") and the why line. `failed` shows "The evidence page
could not be written: <error>". `empty` shows "No brain or repo-docs statement is touched by this design." A
packet with no `evidence` key renders nothing new. Wording lives in `copy.ts`.

**VD10 — run time (added 2026-10-04, owner "A" after the risk review).** The evidence step adds model calls to
the Design job, which today has a 1800 s limit (`agent_monitoring/api/_helpers.py:5775`). The Design job's limit
rises to 3600 s, as a named constant `DESIGN_TIMEOUT_SECONDS` next to `UNDERSTAND_TIMEOUT_SECONDS`
(`_helpers.py:840`) — the same pattern. The job output prints the Design call's seconds and the evidence step's
seconds and call count. Nothing is cut to save time (VD2).
*Note 2026-10-05 (ADR 0259 §5):* `DESIGN_TIMEOUT_SECONDS` now lives in `agent_core/evidence_page.py` (the evidence step needs it; `agent_core` never imports `agent_monitoring`); `_helpers.py` imports it. Value unchanged.

---

## Existing System Fit

- The Design job and its payload build: `agent_core/cli/plan_build.py:580-680`.
- The bundle loader and the reading-pass chunk size: `agent_core/cli/run_inputs.py:17-26`, `:184-201`.
- The verbatim-evidence pattern: `agent_core/close_proposals.py:38-41, 83-114`.
- Packet optional fields: `agent_monitoring/packet_types.py:98-101`.
- The packet renderer used on the Design card: `agent_monitoring/frontend/src/components/PacketContents.tsx:35`.

---

## What stays unchanged, and how it is proven

| Unchanged | Proof in the task files |
|---|---|
| The Analysis run and its packet | Analysis payload keys before/after identical on a stub run (`tasks/01` criterion 4) |
| The Design reply, its prompt and its parse | `git diff` shows no change to the Design prompt strings or `_parse_plan_output` (`tasks/01` criterion 5) |
| A Format A Design reply (questions) | stub Format A run: no evidence call, no `evidence` key (`tasks/01` criterion 3) |
| §11 sign, `feature_spec_build`, `ready-work` ids-only | `git diff` under `agent_monitoring/api/` is only the timeout constant; `plan_submissions.py` untouched (`tasks/01` criterion 6) |
| Old plugin `submit-plan` (phase `full`) | no evidence code on the `full` path (`tasks/01` criterion 3) |
| Packets without `evidence` on the card | rendered unchanged (`tasks/02` criterion 3) |

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **Cutting sources to fit.** A build that sends only the first 20,000 characters passes "the page is written".
   Check: with sources totalling > 40,000 characters, the call count is ≥ 3 and every `ref` appears in some call.
2. **Invented quotes kept.** The model paraphrases. Check: a stub reply with one paraphrased quote keeps 0 of it.
3. **The evidence step blocking the plan.** A raise inside the evidence step that escapes stops the submit.
   Check with a stub that raises: the plan is still submitted with `status: failed`.
4. **Changing the Design prompt** to "also list evidence" — one bigger reply that truncates (ADR 0122). The
   Design prompt must not change.
5. **Evidence on Analysis or carried on supersede.** The Analysis packet must never carry `evidence`; a re-run
   Design writes a fresh page.
6. **`packet_shape_review` flagging the new key** as unknown on an uploaded packet. `evidence` is in
   `optional_fields`, so it must not be flagged.
7. **Raw JSON on the card.** The card must render the list, not a JSON dump.
8. **A Design job killed by the time limit.** A big repo's evidence calls push the job past 1800 s and the run
   dies with no packet. Check: the job is queued with `DESIGN_TIMEOUT_SECONDS` (3600) and the output prints both
   timings.

---

## Boundaries and deferrals (recorded, not decided here)

- Testing the statements against code is spec 93 (local Mode A).
- The close's use of results is spec 95.
- Brain sections still do not reach the Design call itself (VD1); only the evidence step reads them.

---

## Constitutional Alignment — contradiction check (2026-10-04)

| Decision | ADR touched | How |
|---|---|---|
| VD1–VD5 | ADR 0252 §1; ADR 0238 §2 | adds one input use of the bundle; bundle shape unchanged |
| VD2 | ADR 0244 §7; owner memory "understanding is not cost-cut" | split, never cut; every source read |
| VD4 | packet types frozen at six (`packet_types.py:32-36`) | optional key, no new type |
| VD5 | ADR 0039 | fail-open, surfaced |
| VD9 | ADR 0113 | the signer sees the page before signing |

Guardrails: K7 (no test), K8 (no deploy/commit), N2, N17 (this session wrote no code).
