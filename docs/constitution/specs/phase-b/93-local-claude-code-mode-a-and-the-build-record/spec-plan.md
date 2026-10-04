# Spec Plan: Local Claude Code Mode A and Mode B — claims tested against the code, questions without polling, and a one-way build record

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U50** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0252](../../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §2–§10 ·
builds on [0227](../../../../decisions/0227-the-send-direction-gets-a-stateless-ping-and-append-only-session-notes-a-report-channel-never-a-decision-channel.md) (report, never decide),
[0188](../../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) (the deterministic decision record),
[0218](../../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §6 (every question blocks), [0250](../../../../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md) §6,
[0228](../../../../decisions/0228-distribution-is-a-public-marketplace-repo-plus-a-release-attached-wheel.md) (release), [0101](../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) (admission).
**Status:** `partial` · 2026-10-04 · unit U50 · decisions closed 2026-10-04 (read-back ✓ 2026-10-04) · both sessions built, uncommitted, no migration, no new test (session A `tasks/01`+`tasks/02`; session B `tasks/03` — the `feature-build` skill runs Mode A then Mode B, `feature-planning` retired, plugin 0.7.0, help and map updated; criteria 1–8 verified, the dry run on a stubbed admit). **Open:** the owner's `/release-pair` (K8), a live customer run of the skill against a hosted app, and the owner demo (`tasks/03` criterion 9, waits for the release). **Not verified:** a real Claude Code session loading the 0.7.0 plugin, a live `ready-work`/`report-run`, Postgres.
**Request:** none — the ADR 0209 §1 exception (ADR 0252 §11). Owner's words: `~/.claude/plans/local-mode-a-discussion-summary-2026-10-04.md`.

Second of four: [92](../92-design-ends-with-an-evidence-page/spec-plan.md) → **93** → [94](../94-retire-the-web-apps-brain-claim-check/spec-plan.md) → [95](../95-the-close-writes-brain-cards-only-from-code-and-dates-each-check/spec-plan.md).

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-pending-questions-and-the-build-record-on-the-server.md) → [`tasks/02`](tasks/02-admit-packet-writes-the-local-work-file.md) | none | `ready-work` lists the caller's pending questions per request; `report-run` carries a build record that the digest's decision record shows; `admit-packet` writes one local work file with the spec, the evidence page and the task file |
| **B** | [`tasks/03`](tasks/03-the-feature-build-skill-runs-mode-a-then-mode-b.md) | none | the `feature-build` skill runs Mode A (claims, questions, pause) then Mode B (code, PR, build record); the `feature-planning` skill is retired; help and map updated; plugin version bumped |

Order is strict: A → B. The skill calls what A builds.
**Lands after** spec 92 (it reads `evidence`; it also works without it, VD6).
**Test baseline:** 691. No new test (K7). Targeted existing tests at the end of each session only.
**Release:** the plugin and CLI reach customers only through `/release-pair` (ADR 0228), which is the owner's act (K8).

---

## Problem

- `ready-work` returns ids only (`agent_monitoring/plan_submissions.py:789-797`). `admit-packet` prints one line
  (`agent_core/cli/native.py:290-301`). No command gives Claude Code the spec, the evidence page or the task file.
  The task file lives on the approval's `patch_data`, not the packet (`plan_submissions.py:662`).
- `waiting_on_questions` filters on `assigned_to`, not on who asked (`plan_submissions.py:810-821`). A session cannot ask
  "are my questions on this request still open?".
- `report-run` has no field for the developer's answers, claim results or changes
  (`agent_core/cli/reporting.py:47-96`). The digest never shows a native build's findings, and the close never
  reads them (`agent_core/cli/close_update.py:186-216`).
- The `feature-build` skill tests no claim and has no Mode A (`claude_plugin/skills/feature-build/SKILL.md`). The
  `feature-planning` skill drafts Design locally, which ADR 0252 §9 retires.

---

## Decisions Required Before Implementation

All closed 2026-10-04.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Claude Code skill only~~ | ~~owner R2, R10 → ADR 0252 §2~~ |
| ~~2~~ | ~~How the session pauses~~ | ~~owner Q2 → ADR 0252 §5 → VD2~~ |
| ~~3~~ | ~~Tech questions: route refusal or skill rule~~ | ~~owner Q3 → ADR 0252 §4 → VD8~~ |
| ~~4~~ | ~~What carries the build record~~ | ~~C4 → VD3, VD4~~ |
| ~~5~~ | ~~How Claude Code reads the page and the task file~~ | ~~C2 → VD5~~ |
| ~~6~~ | ~~Requests without an evidence page~~ | ~~owner Q5 → VD6~~ |
| ~~7~~ | ~~Local Design drafting~~ | ~~owner R1, C7 → VD9~~ |
| ~~8~~ | ~~No AI-to-AI channel~~ | ~~owner D7 → ADR 0252 §8~~ |

---

## Verified Decisions

**VD1 — the work loop the skill follows.**
```
ready-work → pending questions on this request?  yes → name who has each, stop
                                                no  → read answered_questions
admit-packet --approval-id → work file (spec, evidence page, task file, Mode A results)
Mode A: test each evidence item → confirmed / wrong / not testable
        questions: simple tech → developer in session; complex tech or architecture → ask (tech_lead|architect);
                   product or business → ask (its owner) — after any ask: stop
Mode B: code → tests → apply-patch → PR
report-run --build-record → done (nothing comes back)
```

**VD2 — the pending check (owner Q2).** `ready_work` gains a new key `asked_pending`: one entry per open
`planning_question` approval whose `patch_data.asked_by` is the caller (the same match `answered_questions` uses,
`plan_submissions.py:823-841`). Each entry holds `approval_id`, `dossier_id`, `question`, `persona`, and `assigned_to`
display name or `null`. No age limit: an open question stays listed until it is answered. Existing keys
(`ready`, `sent_back`, `waiting_on_tech_lead`, `waiting_on_questions`, `answered_questions`) are unchanged, so an
old plugin sees the same response plus one key it ignores. No polling anywhere: the skill reads this once at the
start of each run.

**VD3 — the build record shape.** `RunIngestRequest` (`agent_monitoring/api/_helpers.py:675-702`) gains an optional
`build_record` (a pydantic model):
- `tech_answers`: list of `{question, answer}` — answered by the developer in the session;
- `evidence_results`: list of `{id, result: "confirmed"|"wrong"|"not_testable", code_ref, note}` — `id` is the
  evidence item id (`E3`); `code_ref` is `path:line` (required when `wrong`); `note` says what the code does;
- `changed`: list of `{file, what}`;
- `routed_questions`: list of approval ids asked through `ask`.

Bounds: each list ≤ 200 items, each text ≤ 2,000 characters; over a bound → 422 naming the field. Accepted
only when `action` is in `FEATURE_BUILD_ACTIONS`; otherwise ignored. Stored whole at
`context_snapshot.feature_build.build_record` next to `self_check_report` (`agent_monitoring/api/_app.py:2557-2569`).
It is a report (ADR 0227): no gate, approval or signature reads it except the digest and the close (spec 95).

**VD4 — the build record in the decision record.** `_assemble_decision_record`
(`agent_monitoring/api/_helpers.py:8024`) adds `build_records`: for each repo, the latest `succeeded` feature-build
run of this dossier (`runs.dossier_id`, migration 0048) whose snapshot holds a `build_record`. `session_digest._decision_record_section`
(`agent_core/agents/session_digest.py:159`) renders `### Build record — <repo>` with three parts: "Answered by
the developer", "Evidence checked against code" (one line per item: id, result, `code_ref`, note — the quote is
taken from the dossier's signed `feature_spec` `evidence`), and "What changed". Deterministic; Stage 2 never
rewrites it (ADR 0188). No build record → nothing is rendered (no empty heading).
*Note 2026-10-04 (owner, session A):* the match stays on `runs.dossier_id` only. A run reported with only
`--packet-id` stores no `dossier_id` and is not matched, so `tasks/03`'s skill passes `--dossier-id` on every
`report-run --build-record`. Quotes come from the run's own signed `feature_spec` packet, else the dossier's
latest signed one (evidence ids repeat across repos).

**VD5 — the local work file.** `admit-packet` gains `--approval-id`. After a successful admission it fetches the
packet (`hosted_client.get_packet`) and, when `--approval-id` is given, the approval through
`GET /api/approvals/{id}` (a new `hosted_client.get_approval`; the route already accepts any org identity,
`agent_monitoring/api/_app.py:4622`). It writes `.sdlc-agent/work/<packet_id>.md` with four headings: `## Spec plan`
(`spec_markdown`), `## Evidence page` (the items, or VD6's line), `## Task file` (`patch_data.task_file_content`), and
`## Mode A results` (empty, filled by the skill). An existing file is kept as is, so Mode A results survive a
stop. `--print` prints the file path. Without `--approval-id` the task-file heading says "not fetched". Admission
itself is unchanged and still fails closed (ADR 0101).
*Note 2026-10-04 (owner, F2 fix):* only a `--expected-type feature_spec` admission writes the work file;
any other type (for example the devops skill's `deployment_view`) prints the admitted line and exits 0 with no
file. A failed `mkdir`/write after a good admission prints "admitted, but the work file was not written: <reason>"
to stderr and exits 0 — the file is a convenience, admission already succeeded. An `--approval-id` that fails to
load or belongs to another packet still exits 1 with no file. Review finding F2,
`.audit-reports/phase-b-92-95-regression-review-2026-10-04.md`.

**VD6 — no evidence page (owner Q5).** When the packet has no `evidence` key, or `status` is `failed` or `empty`, the work
file's evidence heading says "No claims to check for this request" plus the reason. The skill skips the claim
test and continues.

**VD7 — the report sender.** `agent-cli report-run` gains `--build-record <path to JSON>`. The CLI loads it,
checks it is a JSON object, and sends it as `build_record`. A bad file → exit 2 with a message, nothing sent. The
fail-open spool (`reporting.py:47-96`) keeps the field.
*Note 2026-10-04 (owner, F1 fix):* the CLI checks the file with the server's own model before the spool
flush — `BuildRecord` moved from `agent_monitoring/api/_helpers.py` to `agent_monitoring/build_record.py`
(pydantic only, so the CLI imports it without FastAPI); a miss → exit 2, the field and the reason on stderr,
nothing sent. A 422 from `POST /api/runs` (on the current post or on a spool flush) moves that one record to
`~/.agent-platform/spool/runs.rejected.jsonl` and never blocks the retry spool; any other failure still retries
as before (ADR 0044 correction note 2026-10-04). Review finding F1, same report.

**VD8 — the question rule (owner Q3).** Skill text only. No route change, no new persona. The skill asks the
developer in the session when the question is a simple tech question the developer can answer from the code in
front of them. It uses `agent-cli ask` with `[tech_lead|technical]` or `[architect|technical]` when the tech question is
complex, crosses repos or seams, or changes the design. It uses `ask` with the existing product personas for
any product, business or scope question. After any `ask`, it writes the question into the work file and stops.

**VD9 — local Design retired (owner R1).** `claude_plugin/skills/feature-planning/` is deleted, and its entry is
removed from `scripts/render_agent_rules.py`'s targets (`:71-77`). `FEATURE_PLANNING` rules stay in
`agent_core/agents/feature_planning.py` (the hosted run uses them). The `submit-plan` command and route stay, so
an old plugin keeps working. `feature-build` loses its "offer to revise via feature-planning" line on `sent_back`;
instead it tells the developer the reason and that the revision happens in the web app.

**VD10 — the skill follows CLAUDE.md (ADR 0252 §2).** The skill's first line tells Claude Code to read and follow
the repo's `CLAUDE.md` if one exists.

**VD11 — version.** `claude_plugin/.claude-plugin/plugin.json` `0.6.19` → `0.7.0`.

**VD12 — help.** `docs/help/local-setup-and-integration-qa.md`:
- the FAQ "Do I have to use Claude Code?" (`:67-70`) now says yes, and that the local work runs as a Claude Code
  skill;
- the skill list (`:58-65`) drops feature-planning;
- the `implement-request` command text (`:268-300`) is replaced by "run the feature-build skill", which now holds
  Mode A and Mode B.

---

## Existing System Fit

- `ready_work`: `agent_monitoring/plan_submissions.py:704-850`.
- Runs ingest: `agent_monitoring/api/_app.py:2485-2613`; `RunIngestRequest`: `_helpers.py:675-702`.
- Decision record: `_helpers.py:8024`; the digest renderer: `session_digest.py:159-235`.
- CLI: `agent_core/cli/native.py:239` (`cmd_admit_packet`), `:553` (`cmd_ask`); `agent_core/cli/reporting.py`;
  `agent_core/hosted_client.py:492` (`get_packet`).
- Skill: `claude_plugin/skills/feature-build/SKILL.md` (generated block at `:139-151` stays generated).

---

## What stays unchanged, and how it is proven

| Unchanged | Proof |
|---|---|
| The `ready-work` response for an old plugin | the five existing keys hold identical values before/after on one scratch DB (`tasks/01` criterion 2) |
| `report-run` without `build_record` | a body without it stores the same snapshot as before (`tasks/01` criterion 5) |
| The digest of a request with no native build | its markdown is byte-identical before/after (`tasks/01` criterion 7) |
| Inbox one row per request (ADR 0211), sign-off cards, the close | `git diff --stat` touches none of `Approvals.tsx`, `Inbox`, `close_update.py`, `close_proposals.py` (`tasks/01` criterion 9) |
| Admission fails closed | a refused packet still exits non-zero and writes no work file (`tasks/02` criterion 3) |
| `submit-plan` for an old plugin | the route and `cmd_submit_plan` are unchanged (`tasks/03` criterion 6) |

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **Changing `waiting_on_questions` instead of adding `asked_pending`.** That breaks old plugins' reading. Add a key.
2. **The build record as a decision.** Nothing may read it to open, close or sign anything. Only the digest
   (VD4) and spec 95's close read it.
3. **Rendering the latest run, not the latest per repo.** A two-repo request must show two build records.
4. **Polling.** No loop, sleep or wait command anywhere — the pending check is one read at the start of a run.
5. **The work file overwritten on re-admit.** That loses Mode A results after a stop. An existing file is kept.
6. **Deleting the feature-planning skill without the generator entry.** `render_agent_rules.py --check` then
   fails. Remove both together.
7. **Removing `submit-plan`.** Old plugins break. It stays.
8. **The Stage 2 digest rewriting the build record.** It must live inside the decision record, which Stage 2
   never touches.
9. **Accepting a `wrong` result with no `code_ref`.** Spec 95's correction card needs it; 422.

---

## Boundaries and deferrals (recorded, not decided here)

- What the close does with the build record: spec 95.
- The repo-local `.claude/commands/implement-feature.md` (this repo's own dev loop) is not changed.
- Releasing the plugin and wheel is the owner's act.

---

## Constitutional Alignment — contradiction check (2026-10-04)

| Decision | ADR touched | How |
|---|---|---|
| VD2 | ADR 0218 §6, ADR 0250 §6 | every question still blocks; the stop is conditional |
| VD3, VD4 | ADR 0227, ADR 0188 | report-only; deterministic record |
| VD5 | ADR 0101 | admission unchanged, a file is written after it |
| VD8 | ADR 0252 §4 | skill rule only, as the owner chose |
| VD9 | ADR 0252 §9; ADR 0106 (generated rules) | hosted rules kept; only the plugin target removed |
| VD12 | ADR 0252 §2 amends 0031/0011 | help text follows |

Guardrails: K7, K8 (no commit, no release), N2, N17.
