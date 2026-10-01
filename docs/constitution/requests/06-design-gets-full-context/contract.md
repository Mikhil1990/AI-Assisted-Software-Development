# Contract — request 06

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-01 · **Statements covered:** #1–#6

## Scenario (decider proposed — owner ticked 2026-10-01)

- **Scenario:** "I sign the Analysis on a request, open the request, and on its Design step I see what
  the Design run read — brief, intake answers, learnings, session digests, repo docs, repo profile,
  code facts — each with its version and size, or why it was left out; and in Claude Code,
  `agent-cli plan-context` for the same request prints the same repo docs." ☑ (owner 2026-10-01, #7)
- **Shown on:** app.vyomgrid.com → the request page → Design step, "What this run read" panel; plus
  `agent-cli plan-context` output in a developer's Claude Code. ☑ (owner 2026-10-01, #7)
- **Walk:** (1) open a request that has a brief, an answered intake question and one learning;
  (2) sign section 12; (3) the Design run finishes; (4) the Design step shows all seven inputs with a
  source and size, none blank; (5) the spec text cites at least one repo-docs page and one learning;
  (6) on a repo with no repo-docs set, the panel shows "repo docs — none: not generated yet" and the
  run still finishes; (7) run `plan-context` with the request's ids and see `repo_docs` in the output. ☑ (owner 2026-10-01, #7)

## Hand-over outcomes (evidence UNKNOWN ×4, CONFLICTING ×5)

| Item | Outcome |
|---|---|
| U1 prod `422e003c` got an empty profile / digests? | Moot — the clone helper never writes either (evidence :23, :70); C1/C4 fix it unconditionally; A5/A7 prove it |
| U2 does the worker set `AGENT_REPO_ROOT`? | Moot — C1 makes the database (via the bundle) the source; the `AGENT_REPO_ROOT` routes are untouched |
| U3 inputs the owner treats as served by the Analysis packet | Closed by #1 — all six listed inputs reach Design; overlap with the handover is allowed |
| U4 client-dispatched Analysis path not traced | C3 closed without it (same `plan` command, same loader); its no-break row → NME-1 |
| X1 ledger names the Design job `level-2` | Code is right; ledger corrected by a dated entry; ADR 0221 §2 stands. No ADR |
| X2 digests: database vs `AGENT_REPO_ROOT` folder | C1: the database via the bundle is the source for hosted runs; local routes unchanged. VD |
| X3 ADR 0196 §3 vs code | Code brought into line with 0196 by C1; 0196 not amended |
| X4 ADR 0152 excludes "the section digest" vs ADR 0049 digests as context | Different objects: the bundle gains **session** digests, still excludes the **section** digest. The C1 ADR amends 0152 §1's content list |
| X5 ADR 0152 "same shape" vs only the developer path reads the bundle | Code brought into line by C1; recorded in the C1 ADR |

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | Every planning run reads its inputs from **one source, the runtime-context bundle**, fetched once at run start with the dossier and connection ids the enqueue already carries. The bundle gains `repo_docs`, `session_digests` (the dossier's, from `sessions`), `intake_answers`, `dossier_learnings`; brief and profile are already in it. Amends ADR 0152 §1's content list; fulfils 0152 "same shape" and 0196 §3; closes ADR 0231 §5's delivery question | #1, #3; ev :18–23, :72, :77, :96–97, :119–121 | Server writes more argv files at enqueue, as replay does — a second shape that drifts from Claude Code's (X3/X5) | ADR |
| C2 | **Per input (D1):** brief whole; intake answers whole; learnings whole, newest first; session digests the dossier's, newest first; repo docs the whole set if under cap, else pages in the set's own order to the cap and the rest listed as title + page key; repo profile whole, written to the clone (C4); code facts the PU one-hop render scoped by the brief's `touches` passed as `--files`. All from the bundle | ev :18–23, :61–62, :89 | Repo docs as links only — a run cannot follow links | VD |
| C2a | **Amends C2, 2026-10-01 (owner, #14):** the brief's `touches` is an object `{block_keys, seam_keys, repos, note}`, not file paths. Code facts are scoped by **the blocks**: the realization paths of the bundle's `blocks` whose `block_key` is in `touches.block_keys`, kept where the path is a file in the clone. `--files`, when given, still wins | session A found real briefs name blocks, not files (log 2026-10-01) | Intake writes file paths into the brief (an AI guess, and an intake change); leave code facts `none` (A8 can never pass) | VD |
| C3 | **Other runs (D2):** the same loader runs for Design, hosted `level-2` (Analysis) and the all-in-one `plan` (so also client-dispatched `plan --phase analysis`). No dossier id → repo-scoped inputs only (profile, repo docs) when a connection id is present; neither → nothing new, with a manifest note | ev :30, :41, :95, :106 | Design only — re-creates two shapes (X5) | VD |
| C4 | **Repo profile (D3):** after fetching, the run writes `repo.repo_profile` to `<clone>/.sdlc-agent/AGENTS.md` with the existing `_materialize_repo_profile`, and the dossier's digests to `<clone>/session-digests/`, before Product Understanding runs. Never committed (ADR 0096) | ev :23, :52, :68–72, :103 | Product Understanding reads from memory instead — two read paths for one input | VD |
| C5 | **Claude Code (D4):** repo docs arrive through the existing `plan-context` and `context` commands — same bundle, same slice as C2 — pinned by `context_version` (surfaced, not enforced). The feature-planning and feature-build skills pass `--repo-connection-id` and `--dossier-id` when known. No new command | ev :76–84, :96 | A separate `repo-docs` command, or a file committed to the repo (0096 forbids) | in C1's ADR |
| C6 | **Order and caps (D5):** repo profile → repo docs → code facts → incidents → brief → intake answers → learnings → session digests → Analysis handover → request (static first, ADR 0117). Caps in characters: profile 16k · repo docs 24k · brief 6k · intake answers 6k · learnings 6k · session digests 8k · code facts unchanged (0121). `feature_planning` max_tokens stays 4000 | ev :100 | Brief and answers ahead of repo docs — breaks the cached prefix across clarifying rounds | VD |
| C7 | **Replay / recycle (D6):** re-fetch the bundle at re-run time (latest state; new `context_version` in the manifest). Stashed argv unchanged. When an argv `--clarifying-answers` / `--dossier-learnings` file is present, the bundle's same field is not added again | ev :40, :105 | Pin to the first run's version — drops the answer that triggered the replay | VD |
| C8 | **Missing or too large (D7):** every run records a context manifest — per input: source, `context_version`, characters kept / total, or why absent. Absent → "none: <reason>", run continues. Over cap → trimmed, "trimmed: kept X of Y". Bundle fetch fails → the run fails loudly with a reader-worded error. Stored as an additive `context_manifest` key on the packet the run produces; shown on the request's step. No migration | owner rule: never a silent drop; ev :60 | Carry on silently on fetch failure (today's codebase-map behaviour) | VD |
| C9 | **B4 (D8):** level 1 following the brief's repo list (#12) is out of this request | ev :87–90 | Fold in — a different stage and gate | VD |
| C10 | **Conflicts (D9):** X1, X2 — ledger correction, no ADR. X3, X5 — code into line, no amendment. X4 — the C1 ADR amends ADR 0152 §1. ADR 0217 untouched | ev :117–121 | Leave any open — not allowed | ADR (X4) |

## Steps and acceptance criteria

| Step | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| S1 bundle gains inputs, caps, manifest | Walk 4 sources | A1 | Bundle keeps every old key and adds `repo_docs`, `session_digests`, `intake_answers`, `dossier_learnings`; still no docs mirror, compiled skills, section digest, `work_kind` | `curl …/api/runtime/context?…&dossier_id=… \| jq 'keys'` before/after: old ⊆ new; the four excluded names absent |
| S2 planning runs load it | Walk 3–6 | A2 | Brief reaches Design | Design-step panel row "brief — v<n>, <chars>" |
| | | A3 | Intake answers reach Design | panel row "intake answers — <n>, <chars>" |
| | | A4 | Learnings reach Design | panel row "learnings — <n> rows" |
| | | A5 | Session digests reach Design | panel row "session digests — <n>" or "none: no sessions on this request" |
| | | A6 | Repo docs reach Design | panel row "repo docs — <n> pages, <chars>"; Walk 5 citation |
| | | A7 | Repo profile reaches Design | panel row "repo profile — <chars>", non-zero on an onboarded repo |
| | | A8 | Code facts are scoped | panel row "code facts — <n> files from the brief" |
| | | A9 | Over-cap trims visibly | a repo-docs set over 24k chars shows "trimmed: kept 24000 of <Y>" |
| | | A10 | Fetch failure is loud | with the bundle route blocked, the Design run shows failed with a worded reason, no spec |
| S3 request page panel | Walk 4, 6 | A11 | Seven rows on the Design step, none blank | owner watches on Shown on |
| S4 Claude Code | Walk 7 | A12 | `plan-context` with both ids (PAT set) prints `repo_docs` with the same page keys as A6, and a `context_version` | `agent-cli plan-context --repo-connection-id X --dossier-id Y --output -` |
| No-break | — | N1 | All-in-one `plan` with no dossier and no PAT still writes spec + tasks; manifest "no request — not loaded" | `agent-cli plan --request "…" --repo-path <onboarded>` exit 0 |
| | | N2 | `level-2` still produces the Analysis packet; payload keys = pre-change set + `context_manifest` | key set recorded before the first edit vs after |
| | | N3 | `build` still reads learnings from the admitted spec packet | `git diff` shows the build learnings read unchanged; a build on a learning-bearing packet shows them |
| | | N4 | Test-plan draft and PR goal review read and write the brief as before | `git diff` on `qe_draft.py`, `pr_goal_review.py` empty; a draft on the demo request appears on its page |
| | | N5 | Replay after an answered question carries the answer once | replay manifest: intake answers count = answers given |
| | | N6 | Packet payload keys, incl. `dossier_learnings`, unchanged | `git diff agent_monitoring/packet_types.py` adds `context_manifest` only |
| | | N7 | Client-dispatched `plan --phase analysis` | **NME-1** — row written once answered |
| | | N8 | Whole suite | `uv run pytest` — passed ≥ 691 |
| Demo | the scenario | A13 | Owner walks steps 1–7 | demo on Shown on |

## Out of scope

- B4 / level 1 reading the brief's repo list (#12) — C9, a different stage.
- A7, refresh on push, Section B2/B3 — named out by the owner (#6).
- The section digest in the bundle — stays a gate input (ADR 0152).
- The local `AGENT_REPO_ROOT` session routes — untouched.
- Raising `feature_planning` max_tokens — not evidenced; an empty reply raises at the client (0122) and would show in A6/N2.
- ADR 0217's Proposed status.
