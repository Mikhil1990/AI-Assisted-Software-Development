# CLAUDE.md — how a session runs here

Agent-platform monorepo: a six-agent SDLC loop shipped as a Claude Code plugin, plus a
monitoring/HITL backend. Python (`uv`), FastAPI, SQLite-or-Postgres, React/Vite SPA.

**This file is the entry point for every session.** It does not restate the docs — it routes you
into them and names the process you must follow. Read §1, pick your lane, then follow that lane's
document. Improvising a process instead of following one is the failure this file exists to stop.

**Not Claude Code?** If you are the evidence worker in another harness, stop reading here and
follow [docs/constitution/requests/evidence-worker.md](docs/constitution/requests/evidence-worker.md).

---

## 1. Start here — classify the session before doing anything

| The request is… | Lane | Follow |
|---|---|---|
| Build or finish a spec under `docs/constitution/specs/` | **Spec lane** | §2 — check A-vs-B first, it is one `ls` |
| A change to source (`agent_core/`, `agent_monitoring/`, `cloud_deployment/`, `claude_plugin/`, `vscode_extension/`, `scripts/`) that is *not* part of a scheduled spec | **Code lane** | `/tech-change` → §4 |
| A change of intent — scope, priority, who approves, what's true today | **Docs lane** | `/product-change` → §4 |
| A question about the system | **Answer lane** | §6 routing table; graph first, doc slab second |

Whichever lane you are in, the Product Constitution (§3) and the guardrails bind you. Load them
before you write anything.

**The three universal rules, before any lane:**

1. **Never generate code in a discovery or synthesis session** (N17). Those end at questions and specs.
2. **For ambiguous requests: questions, not code** (`99-execution-enforcement.md`). Ambiguity is a
   trigger to stop and ask, not to pick the likely branch.
3. **Verify with external signal, never self-report** (§5). A checkpoint is not done because you
   believe it is.

---

## 2. The spec lane — the main way work happens here

All planned work is specified as one **spec plan** per shippable capability under
`docs/constitution/specs/<phase>/<NN-slug>/`, with `tasks/` files for the executable steps. Index:
[specs/README.md](docs/constitution/specs/README.md).

**Every spec runs under a request** ([ADR 0209](docs/decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)). A request is one owner objective with a
done-scenario in the owner's own words ("I open X and see Y"), in
[docs/constitution/requests/<NN-slug>/](docs/constitution/requests/README.md). Specs are steps under it; a request
closes only when the owner has seen the scenario working and accepted it. Before writing a new spec, ask
which request it serves; if none, open one (copy `_template/`). Specs without a `**Request:**` line
(everything before 2026-09-24) are grandfathered.

**The session unit is one *or more* task files — never more than one spec.** A spec is normally
several sessions, and a task file may itself be split when its spec says so. Sizing a session to a
whole spec is how a session ends with code written and docs unreconciled.

**A spec may group its task files into named sessions.** When it does, its *Start here* names the groups and **that grouping is the session unit** — do
not silently take more than the group, and do not split it without saying so. **Two conditions bind
every grouped session, and they are what keep a group from becoming a spec-sized dump:**

1. **One migration per session, at most.** A migration plus its store/route/SPA fan-out is the heavy
   half of any task; two in one sitting is how the second one ships unverified.
2. **Each task file's Evaluation Criteria are verified in full before the next task in the group
   starts** — with real signals, not at the end in one pass. A group that reaches its last task with
   the first task's criteria unchecked has already failed, whatever the tests say.

A spec with no grouping keeps the old rule: **one task file, one session.** Either way, if what is in
front of you plainly exceeds what you can implement *and verify* in one sitting, say so at the start
and propose the split — do not start and hope.

**The one thing this file cannot tell you is which spec and task you are on.** The user names it; if
they haven't, ask before reading anything else.

### 2.1 Decide which kind of session this is — do this first

A spec session is one of exactly two kinds, and the spec itself tells you which. Check before
anything else; it is one `ls` and one `sed`:

```bash
ls docs/constitution/specs/<PHASE>/<SPEC-DIR>/tasks/ 2>/dev/null
sed -n '1,12p' docs/constitution/specs/<PHASE>/<SPEC-DIR>/spec-plan.md   # the Status line
```

| The spec has… | The session is | It ends with |
|---|---|---|
| `tasks/` files **and** a Status line saying decisions are closed | **Mode B — Implementation** (§2.3) | code, verified per checkpoint, a dated status entry, log appended |
| no `tasks/`, or open rows in its *Decisions Required Before Implementation* table | **Mode A — Decision & Task Synthesis** (§2.2) | ADRs / Verified Decisions and `tasks/` files — **no code** |

**Running Mode B against a spec with open decisions is the known failure mode**: the model answers
them silently and encodes the guess. If the two checks disagree, treat the spec as not buildable.

§2.2 and §2.3 below are the whole process — there is no separate prompt file to paste from, and you
do not need one. `docs/constitution/coding-tool-prompt.md` holds only the four product-neutral modes
these two map onto; **do not re-inline spec content into it, and do not write a per-spec prompt.**

### 2.2 Mode A — a decision session (spec not yet buildable)

Constitutional **Synthesis Mode** (`coding-tool-prompt.md` §2). Scope is that one spec's decisions
and task files; no implementation code.

- Read the spec plan in full (§*Decisions Required* is the worklist, §*Verified Decisions* is what is
  already closed), the phase's `decisions-required.md`, `90-spec-synthesizer.md`,
  `99-execution-enforcement.md`, the last two entries of `docs/status/direction-wedge.md`, and every
  ADR the spec links. **A decision already carried by an ADR is closed — do not re-ask it.**
- **Interrogate progressively, grounded in repository evidence.** No questionnaire dumps. Reuse prior
  answers, challenge contradictions, name the option you recommend and why.
- **Record each answer where §*Recording answers* says it goes**: a product-shape answer becomes a new
  ADR in `docs/decisions/` (next free number); an implementation-shape answer strikes its row from
  *Decisions Required* and is restated in *Verified Decisions*. Then update the register's counts and
  add a dated line to `docs/status/direction-wedge.md`.
- **Capture every owner statement verbatim** into the request's `statements.md`, the same session,
  prompted or not — rulings, examples, preferences, asides. Never paraphrase into the record.
- **Handover through files** (ADR 0209 §6): the evidence worker writes `evidence.md`; the decider
  reads only request.md + statements.md + evidence.md and writes a one-page `contract.md`, or a
  NEED MORE EVIDENCE list the worker answers in place. A writer expands the contract into
  ADRs/specs/tasks and never re-decides. Model per role: not yet decided (ADR 0209 §6).
- **Two decision weights:** an ADR only for architecture, product shape or a seam; wording, layout
  and behaviour go in the spec's *Verified Decisions*, editable in place with a dated note.
- **Read-back before `decisions-closed`:** one message per request — each statement verbatim |
  where it landed | the recorded sentence; the owner confirms or corrects in one reply. The
  `request_gate.py` Stop hook blocks a linked spec whose statements lack an outcome or a ✓.
- **Only once no decision rows remain**, write `tasks/` files in dependency order, each with a
  **⚠️ Before you start** block, explicit **Steps**, and **measurable Evaluation Criteria** (exact
  counts, structural properties, named commands and expected output). Phase D spec 01's three task
  files are the template.
- **A task file states what was decided; it never re-opens it.** Never phrase a settled decision as a
  fork ("either use the migration tool that was chosen, or a one-off script") — offering a coding
  model the cheap branch of a closed decision guarantees the cheap branch.
- Finish by flipping the spec's **Status** line to *decisions closed <date>; ready to schedule* and
  adding its §*Start here* table. **Stop. Do not implement.**

**Open the session by telling the user** which decisions this spec still has open, which of them you
can close from existing ADRs or repo evidence without asking, and which genuinely need their answer.

### 2.3 Mode B — an implementation session (spec is decision-complete)

Constitutional **Implementation Mode** (`coding-tool-prompt.md` §3).

1. Read, before any code: the spec plan's **§Start here** and **§Review Notes** (the Review Notes name
   the regressions that pass a naive reading of the success criteria — read them now, not at review
   time); the **task file** for the step you're on, starting with its **⚠️ Before you start** block;
   the last two entries of `docs/status/direction-wedge.md`.
2. Read `docs/status/<phase>-implementation-log.md` (create it if absent) for what is already done. It
   is the source of truth for progress — **append a dated entry after each completed step, never
   rewrite an earlier one.**
3. **Run only the related tests, and only at the end** — no baseline run before the first edit. Find
   the test files that import or exercise what you changed (`grep -rl <changed module> tests`) and run
   `uv run pytest <those files>`. Run the whole suite only when the owner asks; the spec's
   §Start here count is then the reference.
4. Implement in **small, testable segments matching the spec's checkpoints** — no monolithic dumps.
5. **Verify each checkpoint as you finish it** against the task file's Evaluation Criteria, with real
   signals (tests, linters, exit codes, terminal output). Do not start the next step until the
   current one's criteria are met.
6. **A closed decision is not a choice.** A struck-through *Decisions Required* row is closed; the
   rejected alternative is named in the linked ADR. Never re-open one, never take the cheaper branch.
7. **A seam requires an ADR** (§3.2 K1) — stop and raise it rather than editing through.
8. **Show the owner the request's scenario as it stands now** before the next slice starts, then
   **close the loop before the session ends** (§9): the dated `docs/status/` entry `/tech-change`
   requires, the implementation-log entry (§2.3.1), and — when the spec's last task is done — its
   Status line.
9. **Report honestly.** If an acceptance criterion could not be verified, say which and why — in the
   implementation log as well as to the user.

**Open the session by telling the user** which step is next according to the implementation log, what
its task file's Before-you-start block asks you to settle, and what you need from them before you
begin. If the work leads into another spec, stop and say so — answering another spec's open decisions
in passing is the failure this lane is built to prevent.

**Stopping mid-task is normal; stopping badly is not.** Finish the step you are on to its criteria,
do not begin a step you cannot verify in the room you have left, and close the loop (§9) for the work
you did — a session that ends with unreconciled docs has to be re-derived by the next one. Then write
the hand-off.

### 2.3.1 The implementation log — what an entry must contain

`docs/status/<phase>-implementation-log.md` is the only thing carrying state between sessions, so an
entry is written for a reader who has none. **Append; never rewrite an earlier entry.**

**Read it through its index, not front to back.** Each ledger opens with a generated, newest-first
**Entry index** giving every entry's date, title and **line range** — the phase-d log alone is over
6,000 lines. Read the ~35-line table, then `sed -n '<start>,<end>p'` the two or three entries you need.
The index is regenerated on Stop; never hand-edit it.

Each entry:

- **Date, spec, task file, and which Steps** of it are now done — by number, not by description.
- **Evaluation criteria: which are met and verified, and by what signal** (the command and its real
  output). Any criterion **not** verified, named individually, with why.
- **Which test files were run and their result** (`uv run pytest <files>`), or "whole suite not run"
  when the owner did not ask for it.
- **Files touched**, and any doc section reconciled or `map/` row updated.
- **Anything the user decided during the session** — plus where it was recorded (an ADR or the spec's
  *Verified Decisions*). A decision that lives only in the log is lost.
- **Exactly where the next session starts**, and what it must settle first.

### 2.4 Where the spec lane stands

**This is a pointer, not a summary.**

- **What is built, and what is left:** the generated table in [§8](#8-state-of-the-world), and the
  full per-spec table in [specs/README.md](docs/constitution/specs/README.md). Both are rendered from
  each spec-plan's `**Status:**` line by `scripts/spec_status_rollup.py`, so neither can drift from
  the specs. **Never hand-edit either one** — edit the spec-plan's Status line and let the Stop hook
  regenerate.
- **What to pick up next:** the [unit catalog](docs/roadmap/unit-catalog.md) — a flat, unordered set of
  independently startable units, each with its own done-condition
  ([ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)).
  Phases are retired as a plan; every existing spec maps to a unit there, and specs are never
  renumbered. **This is the only "what's next" document** ([ADR 0055](docs/decisions/0055-the-unit-catalog-is-the-single-planning-document-the-runbook-is-retired.md)
  retired the root `runbook.md` into it).
- **Which mode a given spec is in:** its own `tasks/` directory and Status line — the §2.1 check.
  A spec listed as `decisions-closed` is Mode B; one with open rows in its *Decisions Required*
  table is Mode A.
- Phases 0/1/B/C specs are **review baselines**, not build instructions (§8 *What is settled*);
  phase-3/04's hold is in the §8 table.
- If a request sounds like the document graph, read the unit catalog before assuming any part of it
  is unbuilt *or* built — the D1–D15 map and its *Still absent* list live in §8 *What is settled*.

---

## 3. The Product Constitution — the workshop you load before writing

Two layers, both binding. The **core constitution** (`docs/constitution/00`–`99`,
`coding-tool-prompt.md`) says *how to ask and decide* and is product-neutral — **never edit it to make
a product rule fit** (N14). The **product constitution**
([docs/constitution/product/](docs/constitution/product/README.md)) says *what is true here*.

### 3.1 Load order

1. [guardrails.md](docs/constitution/product/guardrails.md) — adopt the boundaries before writing anything.
2. [product-rules.md](docs/constitution/product/product-rules.md) — layout, seams, change-impact hints.
3. [knowledge-architecture.md](docs/constitution/product/knowledge-architecture.md) — route to the doc slab you need.
4. [skills-handbook.md](docs/constitution/product/skills-handbook.md) — S1–S11, the procedure for a task you've done before.
5. [map/](docs/constitution/product/map/README.md) — the implementation graph: feature→file, module edges, runtime flows, data contracts, public surfaces. **Read before changing code**, and answer "what breaks if I touch this?" by joining its edge tables rather than grepping.

Rules live in 1–4; **wiring lives in `map/`**. Rules change rarely; the map changes whenever a
surface, contract, module edge, agent, skill, adapter, or env var does — that trigger list is exactly
the Ask-First list, so **if a change needed an ask, it needs a map edit.**

### 3.2 Guardrails — where the full list lives

The full Always Do / Ask First / Never Do table, with rationale, lives in
[guardrails.md](docs/constitution/product/guardrails.md) — that is the source of truth, load it
before writing anything. `product-rules.md` §6 carries a binding summary that agents read whole as
prompt context; this file does not restate the table — a third copy would drift. (The machine-read
surface is the materialized repo profile, ADR 0097 §3.)

**Always Do** = autopilot-safe. **Ask First** = do the work, surface the decision before it lands.
**Never Do** = a boundary; if the task requires it, stop and say so. The handful of rule IDs cited
elsewhere in this file — N2 (never re-index the graph from the CLI), K1 (a seam requires an ADR), K7
(ask before adding tests), K8 (ask before any commit/push/PR/publish), N14 (never edit the core
constitution unasked), N17 (never generate code in Discovery or Synthesis mode) — are the ones you'll
hit most often; the rest are in `guardrails.md`.

### 3.3 Escalation protocol

When a task appears to require a **Never Do** or an unresolved **Ask First**: follow
[guardrails.md](docs/constitution/product/guardrails.md) § Escalation protocol — stop before the
boundary, do the part that doesn't cross it, name the rule and evidence, and record an ADR when
the rule was seam-shaped (K1/N9).

---

## 4. The non-spec lanes

| The request is… | Skill | Loop |
|---|---|---|
| A change of intent — scope, priority, who approves, what's true today | `/product-change` | place it in the right layer → write it in **one** place → refresh the bridge index |
| A change to the code | `/tech-change` | **docs → code → docs**, never code first |
| Maintenance: architecture shape, docs truth, code↔docs alignment, docs/code simplification, end-of-day review — never feature work | `/architecture-review`, `/code-simplify`, `/code-docs-align`, `/docs-truth-check`, `/docs-simplify`, `/eod-review` | ground rules, scope and loop order in [.claude/skills/README.md](.claude/skills/README.md) |

`/tech-change` is not advisory — it is S1 in the handbook, and its SKILL.md carries the full
docs → code → docs loop. Load the skill and follow it. `/product-change` is S2 the same way, and
**never re-argue a decision inside `status/`.**

The `docs_sync` PostToolUse hook (`scripts/hooks/docs_sync_nudge.py`) names the doc sections bound to
each file you edit. **That list is the reconcile set, not a suggestion.**

Other recurring procedures are S3–S11 in the [skills handbook](docs/constitution/product/skills-handbook.md).

---

## 5. Verification — the Verifier is not optional

`coding-tool-prompt.md` §4. Models are statistical simulations; systematic verification, not
diligence, is what raises quality.

- **Criteria up front.** Measurable — exact counts, structural properties, named commands and their
  expected output — defined in the spec before implementation, never qualitative.
- **External signal only.** `uv run pytest` exit code and output, `claude plugin validate --strict`,
  `git status`/`diff`, the actual JSON a CLI helper emits. Never LLM self-report.
- **Peer critique.** Run a critic pass against the stated criteria — consistency check, devil's
  advocate — before calling a checkpoint done.
- **No checkpoint is complete until every criterion is met and verified.** Say which criteria you
  could not verify and why, rather than letting them pass silently.

---

## 6. Where the answer lives (route here before searching)

| Question | File |
|---|---|
| **Why this product exists at all** — the thesis, the bet, the two sync problems | [docs/vision/product-vision.md](docs/vision/product-vision.md) (then `objective.md`, `spec-ontology.md`) |
| Why this scope / what's being built now | [docs/status/direction-wedge.md](docs/status/direction-wedge.md) |
| Which integrations exist or are missing | [docs/status/connectors.md](docs/status/connectors.md) |
| What the backend/UI ships | [docs/status/backend-ui.md](docs/status/backend-ui.md) |
| Plugin layout / test / publish flow | [docs/status/plugin-packaging.md](docs/status/plugin-packaging.md) |
| What's still open | [docs/status/not-built.md](docs/status/not-built.md) |
| **What the hosted web app just did** — testing or debugging after using app.vyomgrid.com | **Operator-only — do not copy to clients, plugin text or request prompts.** Don't hand-write KQL. Run `uv run --with azure-monitor-query agent-cli logdigest --provider azure --workspace-id e51f3f6d-c61b-45a2-9b1c-3bc4bb857e3d --window 15m --out /tmp/logdigest.jsonl` (widen `--window` as needed; `--correlation-id <OperationId>` to narrow; `--all` for successful requests too) and read the printed `.md` first, the JSONL only for detail. **If the output says `App Insights was NOT read`, tell the user that line and its fix (e.g. `az login`) before anything else** — never debug from a file-only digest as if it were complete. Signs in with the user's own `az login` ([ADR 0126](docs/decisions/0126-the-log-digest-window-query-may-fall-back-to-the-local-az-cli-sign-in.md)) |
| The session queue / per-stream ledgers | [docs/status/backlog.md](docs/status/backlog.md); `docs/status/{frontend-ux,agent-context,deployment,stakeholder-sync}.md` (§10) |
| **What the hosted app's production database actually stores** — data-quality review of the product brain / repo docs | **Operator-only — do not copy to clients, plugin text or request prompts.** Run `uv run python scripts/proddb.py` (not in the customer wheel, ADR 0255; reads with the user's own `az login`; read-only — it downloads a point-in-time snapshot and digests it, never writes back) and read the printed `.md` first, the JSONL for per-table NULL counts and the named brain checks. `--keep-db <path>` keeps the snapshot for heavier ad-hoc SQL. The first fetch can take a minute (SCM cold start). Do not write to the remote DB through Kudu — diagnose, propose, and let a human decide |
| **What to pick up next** | [docs/roadmap/unit-catalog.md](docs/roadmap/unit-catalog.md) — the flat unit catalog that replaced the phases ([ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)) |
| What is specified, and its build status | [docs/constitution/specs/README.md](docs/constitution/specs/README.md) |
| What a spec is still waiting on | `docs/constitution/specs/<phase>/decisions-required.md` |
| Roadmap for one phase (**historical only** — phases are retired) | [docs/archive/roadmap/](docs/archive/README.md) — superseded as a plan by [ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md); never plan from it |
| How the system works (arc42) | [docs/architecture/](docs/architecture/01-introduction-and-goals.md) |
| **How one standing workflow runs, step by step, with code anchors** — connect a repo / build the product brain / connect a cloud / keep it current; and the request→close work cycle | [docs/architecture/workflows/](docs/architecture/workflows/01-repo-and-product-brain.md) — [01 repo & product brain](docs/architecture/workflows/01-repo-and-product-brain.md) · [02 persona work cycle](docs/architecture/workflows/02-persona-work-cycle.md) |
| What one agent does | [docs/architecture/blocks/](docs/architecture/blocks/README.md) |
| How the code is wired | [docs/constitution/product/map/](docs/constitution/product/map/README.md) |
| Why a design is the way it is | [docs/decisions/](docs/decisions/) — the index is [architecture/09](docs/architecture/09-architecture-decisions.md), generated from the ADRs themselves |
| Which ADRs are current for a topic, grouped by theme (check BEFORE grepping docs/decisions/) | [architecture/09](docs/architecture/09-architecture-decisions.md) § How these group — the thematic map names each theme's ADRs, marks superseded ones ❌, and gives the current-truth pointer for clusters that were re-decided |
| Who approves what | [docs/product/hitl-decision-model.md](docs/product/hitl-decision-model.md) |
| An approval as a data structure | [docs/product/approval-model.md](docs/product/approval-model.md) |
| What it talks to, and how | [03 — Context & scope](docs/architecture/03-context-and-scope.md) § Technical context |
| How the code is organized | [05 — Building block view](docs/architecture/05-building-block-view.md) |
| What happens at runtime, including **when a human rejects** | [06 — Runtime view](docs/architecture/06-runtime-view.md) |
| What's known-broken or undecided | [11 — Risks & technical debt](docs/architecture/11-risks-and-technical-debt.md) |
| Which numbers we still owe | [10 — Quality requirements](docs/architecture/10-quality-requirements.md) § Numbers still owed |
| What to check when reviewing a feature against its spec | that feature's spec plan § Review Notes |
| Which surface is *the product* | [ADR 0030](docs/decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) — the hosted web app; the plugin/CLI is its runtime |
| What is actually sold, and why we don't bet on one coding tool | [ADR 0031](docs/decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) — an org connection |
| How anything signs in | [ADR 0032](docs/decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) — through the hosted web app, always |
| What each persona sees | Every user in an org sees the same four-location shell ([ADR 0018](docs/decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md), [phase-d/04](docs/constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md)) |
| How a customer onboards **today** (repo, cloud) — the published in-app Help pages | [docs/help/connect-your-repo-and-cloud.md](docs/help/connect-your-repo-and-cloud.md) (Getting started); security, permissions and audit logs in [docs/help/onboarding.md](docs/help/onboarding.md); Claude Code in [docs/help/local-setup-and-integration-qa.md](docs/help/local-setup-and-integration-qa.md). `docs/help/` holds only published pages, rendered by `scripts/render_help_docs.py` |
| What connecting a repo **should** leave behind (git file + hosted how-to and brain — vision, not built) | [docs/vision/future-activities.md](docs/vision/future-activities.md) §D |
| **How to improve the cloud-connector experience** (what the panel does, what the API returns, what to build next) | [docs/roadmap/connector-experience-playbook.md](docs/roadmap/connector-experience-playbook.md) — the forward-looking brief; the three field records in `docs/archive/help/` are the dated evidence behind it |
| The long-term ~20-agent catalog | [docs/vision/components/](docs/vision/components/README.md) |
| The persona-owned document layer, long-term | [docs/vision/spec-ontology.md](docs/vision/spec-ontology.md) |
| **What the product brain is, and why one product with many repos needs it** — problem, target, what exists today (vision, not built) | [docs/vision/the-product-brain.md](docs/vision/the-product-brain.md) |
| Product brain vs constitution (shared product file set + thinner repo constitution), feature-close updates (vision, not built) | [docs/vision/future-activities.md](docs/vision/future-activities.md) |

**This table is the one authored routing table in the repo**
([ADR 0066](docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
`docs/README.md` and `constitution/product/knowledge-architecture.md` point here rather than
restating it — add a row here, not there. `docs/README.md` remains the map of the docs *tree*
(layers, arc42 section list, conventions). Prefer one sub-page over a whole ledger.

**Never read an answer from [`docs/archive/`](docs/archive/README.md)** — superseded material,
excluded from the docs↔code bridge, never a reconcile target. `product/dashboard-spec.md` lives
there now: it is still the most detailed screen inventory in the repo, and must not be followed.

**Docs layering law** ([ADR 0004](docs/decisions/0004-docs-layered-by-volatility-and-audience.md)):
`architecture/` = how it works, links to status rather than inlining it · `product/` = who decides
what · `decisions/` = why, **kept current in place** · `status/` = what's true today, **dated ledgers** ·
`roadmap/` = what's next · `vision/` = where this ends up, never written as though built (when it
disagrees with `architecture/`, architecture wins) · `constitution/` = how to ask, decide, specify.

---

## 7. Code discovery — use the graph, then read narrowly

The repo is indexed in `codebase-memory-mcp` (project
`home-mikhil-shetty-Desktop-sdlcEngineering-AI-Assisted-Software-Development`).
**Graph first, doc slab second, whole-file read last.** `auto_index` is
**false** and must stay false: several MCP servers run against one SQLite DB that tolerates a single
writer, so re-index only through the MCP `index_repository` tool, never the CLI, while a session is
open (N2, [ADR 0010](docs/decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)).

- `search_graph(query=..., limit=15)` — **always pass `limit`**; the default is 200 and costs ~1.6k
  tokens per call.
- `get_code_snippet(qualified_name)` — exact symbol source. Cheaper and more precise than reading the
  file; `agent_core/cli/` is a 17-module package (ADR 0088).
- `trace_path(function_name, mode=calls|data_flow)` — call chains instead of repeated greps.
- `search_code(pattern, mode="compact", limit=10)` — graph-ranked grep when you need text.
- `get_architecture(aspects=["overview"])` — structure; skip `file_tree`.
- `manage_adr(mode="sections")` — the ADR digest. It is a **convenience copy**: a graph rebuild wipes
  it. If it returns `[]`, re-register a condensed index of `docs/decisions/` through the **MCP tool**.

`Read` a whole module only when you are about to edit it (and you must Read before editing).

**Docs live in the graph too** (every `.md` file, every heading as a `Section` node). Use them as
a router, then read only the slab you need:

```
search_graph(label="Section", name_pattern=".*[Aa]pproval.*", limit=10)
query_graph("MATCH (s:Section) WHERE s.file_path = 'docs/status/backend-ui.md'
             RETURN s.name, s.start_line ORDER BY s.start_line")
sed -n '<start>,<next-start>p' docs/status/backend-ui.md
```

`Section` nodes carry the heading and its line number, not the body — that is what makes them cheap.

After a graph refresh, re-project the map: `uv run python scripts/codebase_memory_to_codebase_map.py`
(S8). `codebase-map.json` is the input every deterministic score reads.

---

## 8. State of the world

**The build-status half of this section is generated — do not hand-edit it.** Build status has
exactly one source — each spec-plan's `**Status:**` line — and everything else is rendered from it
by `scripts/spec_status_rollup.py`, which the Stop hook runs in `--check` mode.

<!-- BEGIN GENERATED: spec-status -->
<!-- Generated by scripts/spec_status_rollup.py from each spec-plan's Status line. Do not hand-edit: run `uv run python scripts/spec_status_rollup.py --write`. -->

**142 of 166 specs are built.** Test baseline: `691 passed`.

Everything still open, and nothing else, is listed here — generated from each spec-plan's Status line, so it cannot drift from the specs the way a hand-written summary did (the test baseline is the highest verified `N passed` in the implementation logs):

| Spec | Unit | State | Detail |
|---|---|---|---|
| [phase-3/03](docs/constitution/specs/phase-3/03-incident-alert-ingestion/spec-plan.md) | — | ❌ Not built | deferred until a customer needs it — the agent exists, the live trigger does not |
| [phase-3/04](docs/constitution/specs/phase-3/04-frontend-error-digest/spec-plan.md) | — | ⏸ On hold | Decision 1 closed 2026-08-24 (hold); decisions 2–6 not yet asked — reopening restarts Mode A at Decision 2. The scheduler half of its blocker was built by phase-4/03; the real-production-traffic half stands |
| [phase-b/100](docs/constitution/specs/phase-b/100-repo-docs-tab-with-a-file-tree/spec-plan.md) | U59 | 🟡 Partial | decisions closed 2026-10-18 (read-back of request 13 #1–#13 ✓ 2026-10-18) · all three task files built in session A, uncommitted, no migration, no new test; every criterion of tasks/01 and tasks/02 and A7 verified on a local stack (production snapshot copy, real `uvicorn`, Playwright). **Open:** the owner's demo (`tasks/03` criterion 3 / A8, waits for a deploy the owner asks for). **Not verified:** a non-GitHub repo in production (checked only by a temporary edit on the local copy), Postgres (no store change), the live site. Also fixed: opening a `decisions` page blanked the app (those pages are stored with no commit) |
| [phase-b/19](docs/constitution/specs/phase-b/19-webhook-receiver-packaging/spec-plan.md) | R1 | 🟡 Partial | Mode A closed ([ADR 0058](docs/decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md) one-function-per-cloud + [ADR 0060](docs/decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md) catcher-only-in-customer-cloud + VD1–VD4). **`tasks/01`–`02` implemented** — contract table `map/05` §6.1, manifest `webhook-bundle.json`, `map/03`/`phase-1/07` reconciled (`01`); `agent-cli package-webhook --cloud azure｜gcp｜aws`, the per-cloud ADO route on all three entry points, `enqueue_webhook_job` → `POST /api/jobs` via `hosted_client.post_job` (`02`); pytest 161, no new tests (K7). **`tasks/03` is the only step left** — live deploy against real cloud credentials + a signed-webhook `200` check, a separate session; it flips this line to `built`. **2026-09-28 ([ADR 0226](docs/decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)):** the ADO route is retired from all three entry points and the manifest — `tasks/03` now covers the `/github-webhook` route only. |
| [phase-b/45](docs/constitution/specs/phase-b/45-corpus-fact-proposals/spec-plan.md) | U6 | 🟡 Decisions closed | decisions closed 2026-09-18; ready to schedule · one session, tasks 01 → 02, no migration |
| [phase-b/62](docs/constitution/specs/phase-b/62-the-hosted-workers-internal-admission-credential/spec-plan.md) | R21 | 🟡 Partial | decisions closed 2026-09-22 ([ADR 0191](docs/decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md), all seven decisions VD1–VD7). **`tasks/01`+`02` built** this session — credential store + migration `0064` (`01`); orchestrator injection, refusal wording, `doctor` check, docs (`02`); no new tests (K7). **`tasks/03` is the only step left** — a live deploy against the production App Service + re-dispatch of the four originally-failed jobs, a separate session; it flips this line to `built`. Stream `deployment`. |
| [phase-b/69](docs/constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md) | U19 | 🟡 Partial | decisions closed 2026-10-01; session A built (`tasks/01`+`02`, phase-b log 2026-09-24); **session B built 2026-10-01, uncommitted** (`tasks/03` Steps 1–6; route/bucket verified against a scratch DB, build passes). **Not verified:** the full `uv run pytest` (owner said not to run), `agent-cli ask` against a live `serve`, the §01/§03 counts card in a browser, Postgres. Flips to `built` when those are recorded · no migration · (B was `tasks/03`, which now carries the §01/§03 counts; `tasks/04` retired — dialog half by [ADR 0211](docs/decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md)), no migration · ADRs [0203](docs/decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)–[0206](docs/decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) |
| [phase-b/70](docs/constitution/specs/phase-b/70-the-qa-sign-off-check-on-the-pr/spec-plan.md) | U20 | 🟡 Partial | tests 683 → 683 (6 pre-existing failures unrelated to this spec, unchanged before/after) · decisions closed 2026-09-24 ([ADR 0207](docs/decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md)). **Session A `tasks/01`+`tasks/02` built** — the check calls (`create_check_run`/`update_check_run`/`GitHubPermissionMissing`/`QA_CHECK_NAME` in `github_api.py`), the `qe-draft` opener (`qe_draft._open_qa_check`), the `qa-check` closer (`agent_core/cli/qa_check.py`, new), the two close points (`api_sign_packet`, `resolve_approval_decision`), §10's `qa_check_error` surface, and the permission/help docs — all evaluation criteria verified against a stubbed GitHub client and a real `TestClient`; no new tests (K7); no migration. **`tasks/03` is the only step left** — live deploy + accepting `Checks: write` on installation `161611809` + a signed-check `200` verification against a real PR, a separate session; it flips this line to `built`. |
| [phase-b/77](docs/constitution/specs/phase-b/77-split-planning-analysis-then-design/spec-plan.md) | U34 | 🟡 Partial | code landed in `d57ca0a`; close-out verified 2026-10-01 against the code as it is now — all criteria met except `tasks/01` criterion 2's literal "no `spec_markdown` key" (the Analysis packet carries `spec_markdown: ""`, `plan_submissions.py:356`); the full `uv run pytest` and a CLI-level stub-LLM run of the `full`/`analysis` paths are not recorded. No migration. |
| [phase-b/80](docs/constitution/specs/phase-b/80-request-page-sequence/spec-plan.md) | U37 | 🟡 Partial | `tasks/01` code-complete, uncommitted, `uv run pytest` pending; not deployed — do not ship ahead of S8. |
| [phase-b/86](docs/constitution/specs/phase-b/86-a-shipped-feature-updates-only-what-it-changed/spec-plan.md) | — | 🟡 Partial | units U43 + D19 · all seven task files built; session D's `tasks/07` criteria 1–4 verified (test `1 passed`, help `--check` 0, rollup `--check` 0, map greps). **Not verified:** the live demo (criterion 5: the shipped close on app.vyomgrid.com after the owner's deploy of `abbfd20`; the close-without-shipping half has no second request to watch), the full `uv run pytest` (criterion 6, owner, baseline 691), `tasks/05` criterion 5 (waived, statement #59), `tasks/06` criterion 7's browser screenshots, Postgres, a real model's verdicts. Flips to `built` when the demo and the full run are recorded · no migration · one owner-approved test |
| [phase-b/87](docs/constitution/specs/phase-b/87-design-gets-full-context/spec-plan.md) | U44 | 🟡 Partial | session A built `tasks/01`–`02`; session B built `tasks/03` (the "What this run read" panel, verified in a browser on a local stack) and `tasks/04` (`plan-context`/`context` print `repo_docs` and the other run inputs; both SKILL.md files, plugin 0.6.16, map rows 02–05 and the help paragraph) — and contract C2a (code facts scoped by the brief's blocks, A8 verified on an object-shaped `touches`). **Not verified:** the owner's live demo (A13, waits for the owner's deploy); the full `uv run pytest` (N8 — owner said not to run tests this session; no count claimed against 691); the `qe-draft` draft appearing (N4 — needs a real GitHub App credential; the diff to `qe_draft.py`/`pr_goal_review.py` is empty); Postgres; a real model. No migration, no new test. |
| [phase-b/88](docs/constitution/specs/phase-b/88-trust-your-recommendation/spec-plan.md) | U45 | 🟡 Partial | session A code-complete (`tasks/01` + `tasks/02` steps all done, uncommitted, no migration, no new test). **Open:** the owner demo (`tasks/02` criterion 8, waiting for owner deploy). **Not verified (owner said stop tests, statements #11–#12):** the full `uv run pytest` (baseline 691), the stub-model intake runs and browser screenshots (`tasks/01` 1-run half, 2–4; `tasks/02` 1–3), the live `auto-persona-decision` skip (`tasks/02` 4b) |
| [phase-b/89](docs/constitution/specs/phase-b/89-the-spec-carries-a-checkable-list/spec-plan.md) | U46 | 🟡 Partial | both sessions built, uncommitted, no migration, no new test (`tasks/01` session A; `tasks/02` session B, SPA only, `npm run build` exit 0, criteria 1–6 verified on a local stack). **Open:** the owner demo (`tasks/02` criterion 7, waits for a deploy the owner asks for) and the full `uv run pytest` (owner runs it; baseline 691). **Not verified:** a live `serve` + `submit-plan` and a real model's reply (session A), Postgres, the Sign *button* click (Sign was proven through the `/approve` route it calls). |
| [phase-b/90](docs/constitution/specs/phase-b/90-level-1-follows-the-briefs-repo-list/spec-plan.md) | U47 | 🟡 Partial | decisions closed 2026-10-01 (read-back #1–#9 ✓); both sessions built, uncommitted, no migration, no new test (`tasks/01` session A verified A1–A4/N1–N3 on a scratch SQLite DB with a stub model; `tasks/02` session B, SPA only, `tsc` and `npm run build` exit 0, A5–A9 verified on a local stack with Playwright). **Open:** the owner's demo (`tasks/02` criterion 7 / A10, waits for a deploy the owner asks for) and the full `uv run pytest` (N4, owner runs it; baseline 691). **Not verified:** Postgres, a real model's choice of repo names, the Sign *button*'s production path. |
| [phase-b/91](docs/constitution/specs/phase-b/91-understanding-reads-every-ticked-folder/spec-plan.md) | U48 | 🟡 Partial | decisions closed 2026-10-02 (read-back of request 05 #70–#88 ✓, #89); ready to schedule · four sessions A–D, session A first (`tasks/01` → `tasks/02`) · no migration, no new test · **session A built 2026-10-02, uncommitted** (`tasks/01` + `tasks/02`; scratch-verified on personalAgent/agentWhatsAppInterface checkouts). **Not verified:** VD13 (the hosted `map_built.endpoints`, waits for the owner's deploy of this code), the full `uv run pytest` (owner runs it, baseline 691), a real model's marks, Postgres. **Sessions B + C built 2026-10-02, uncommitted** (`tasks/03`, `tasks/04`, `tasks/05`, one widened run, statements #96–#98; scratch-verified with a stub model on a `git archive` copy of personalAgent; **no test of any kind was run**, owner's instruction). **Not verified (B + C):** VD13 (the deployed code has not yet re-indexed personalAgent: `endpoints` 0 in a snapshot from before the deploy — needs a Settings Re-read), the hosted run time against the 1800 s job limit (about 24 calls per full read of personalAgent), a real model's skip marks and descriptions, `tests/test_repo_docs_storable.py`, the two `tasks/05` tests, the full pytest, Postgres, the owner's A12 demo. Note: 19 folders sit under personalAgent's labelled paths (the task file's 22 includes 3 unticked). **Session D built 2026-10-02, uncommitted** (`tasks/06` — fold hint, Add caller, Start fresh; `tasks/07` — map rows 01/03/04/05, workflow rows 2.11/4.5, help copy, VD10 note; no migration, no new test, **no test of any kind run**, statement #100). `tasks/06` criteria 1–6 verified on a local stack (Playwright, real `uvicorn`, hash dump before/after `--fresh`, `npm run build` exit 0). **All seven task files are now built; the spec stays `partial` — not verified:** VD13 (a Settings Re-read of personalAgent on the deployed code, then `agent-cli proddb` → `map_built.endpoints` ≥ 4), the owner's A12 demo on app.vyomgrid.com (waits for a deploy the owner asks for), the full `uv run pytest` (owner, baseline 691) and the targeted tests, a real model's skip marks/descriptions, Postgres (`clear_product_roster` and `replace_unknown` written for both backends, no live run), the hosted run time against the 1800 s job limit, a Start fresh that reads a real repo. Flips to `built` when the demo and the full run are recorded |
| [phase-b/92](docs/constitution/specs/phase-b/92-design-ends-with-an-evidence-page/spec-plan.md) | U49 | 🟡 Partial | decisions closed 2026-10-04 (read-back ✓ 2026-10-04) · both sessions built, uncommitted, no migration, no new test (`tasks/01` session A; `tasks/02` session B, SPA only, `npm run build` exit 0, criteria 1–6 verified on a local stack with Playwright). **Open:** the owner's demo (`tasks/02` criterion 7, waits for a deploy the owner asks for) and the full `uv run pytest` (owner runs it; baseline 691). **Not verified:** a real model's evidence reply and real run time against the 3600 s limit (stubs only), the saved packet through `submit_plan` → `/api/packets` end to end (the Design card was verified on seeded packets), Postgres. |
| [phase-b/93](docs/constitution/specs/phase-b/93-local-claude-code-mode-a-and-the-build-record/spec-plan.md) | U50 | 🟡 Partial | decisions closed 2026-10-04 (read-back ✓ 2026-10-04) · both sessions built, uncommitted, no migration, no new test (session A `tasks/01`+`tasks/02`; session B `tasks/03` — the `feature-build` skill runs Mode A then Mode B, `feature-planning` retired, plugin 0.7.0, help and map updated; criteria 1–8 verified, the dry run on a stubbed admit). **Open:** the owner's `/release-pair` (K8), a live customer run of the skill against a hosted app, and the owner demo (`tasks/03` criterion 9, waits for the release). **Not verified:** a real Claude Code session loading the 0.7.0 plugin, a live `ready-work`/`report-run`, Postgres. |
| [phase-b/94](docs/constitution/specs/phase-b/94-retire-the-web-apps-brain-claim-check/spec-plan.md) | U51 | 🟡 Partial | session A built 2026-10-04, committed (`tasks/01` + `tasks/02`; migration 0071 drop; one test file deleted, owner-approved; no new test). Verified on scratch SQLite: migration round trip, ratified count equal, scratch `onboard-repo` exit 0 with repo docs and no `brain_claims` step, close card without `claim_checks`, `npm run build` 0, old close card renders in a browser. **Not verified:** Postgres (store functions removed from both backends, no live run), the deploy (the owner's), and `tasks/02` criterion 5 as written (its grep still names request 05's verbatim records, two dated ledgers and this unit's own catalog rows — none editable). Flips to `built` after the owner's deploy |
| [phase-b/95](docs/constitution/specs/phase-b/95-the-close-writes-brain-cards-only-from-code-and-dates-each-check/spec-plan.md) | U52 | 🟡 Partial | decisions closed 2026-10-04 (read-back ✓ 2026-10-04) · both sessions built, uncommitted (A is `a71f5b9`), one migration (0072), no new test. Session B `tasks/02` criteria 1–7 verified on scratch SQLite and a local stack. **Open:** the owner's demo (`tasks/02` criterion 9, waits for a deploy and plugin release the owner asks for). **Not verified:** Postgres (setter written, no live run), a real model's ops, a live merged PR, the full `uv run pytest` (two `test_onboard_repo_local_reporting.py` tests fail on `HEAD` too, unrelated). |
| [phase-b/96](docs/constitution/specs/phase-b/96-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request/spec-plan.md) | U53 | 🟡 Partial | decisions closed 2026-10-11 (read-back ✓ 2026-10-11) · all three sessions built (A + B committed in `506bf31`; C — `tasks/03`, the panel, help, block doc, workflow 02 and map rows — uncommitted) · one migration (`0073`) · no new test. **Open:** the owner's demo (`tasks/03` criterion 7, waits for a deploy the owner asks for). **Not verified:** a real model's pick, Postgres, a hosted run, the full `uv run pytest` (owner runs it; baseline 691). Flips to `built` when the owner has seen criterion 7 and the full run is recorded |
| [phase-b/97](docs/constitution/specs/phase-b/97-questions-and-sign-offs-open-in-a-large-panel/spec-plan.md) | U54 | 🟡 Partial | decisions closed 2026-10-12 (read-back of request 11 #24–#25 ✓) · both task files built in one session, uncommitted, no migration, no new test (`tasks/01` question panel; `tasks/02` sign-off panel, footer assignee, docs). Criteria 1–5 and the screenshot checks verified on a local stack (scratch SQLite, real `uvicorn`, Playwright). **Open:** the owner's demo (`tasks/02` criterion 6 / A13, waits for a deploy the owner asks for). **Not verified:** the Auto checkbox at run time (only `business_stakeholder` is covered, so §11 never shows it), pixel compare of 1024/768 against the mockup, a real model's `flow` (phase-b/98), Postgres (no store change), the four `Dossier.test.tsx` tests (fail, not baselined), the full `uv run pytest`. |
| [phase-b/98](docs/constitution/specs/phase-b/98-each-option-carries-its-workflow-diagram/spec-plan.md) | U54 | 🟡 Partial | decisions closed 2026-10-12 (read-back of request 11 #27–#29 ✓ 2026-10-12) · `tasks/01` + `tasks/02` built in one session (owner's override, request 11 #32), uncommitted, no migration, no new test; criteria verified with scratch scripts, a scratch SQLite stack, the live CLI and the visual harness. **Open:** `tasks/03` — the owner's deploy and `/release-pair` 0.7.5, the measured first live runs (A16), the owner's Walk (1)–(5) (A17). **Not verified:** a real model's `flow`, Postgres (`plan_submissions` path not run), the spec-decision question opened through its real turn order (the scratch dossier never left intake), the full `uv run pytest` (baseline 691) |
| [phase-b/99](docs/constitution/specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) | U55 | 🟡 Partial | decisions closed 2026-10-12 (read-back of request 12 #1–#10 ✓ 2026-10-12) · **both sessions built, uncommitted, migration 0074** (session A `tasks/01`–`03`; session B `tasks/04`–`05` — `change_log` + 33 triggers on both backends, the stream reads it, pruning, map/workflow/deployment docs) · no new test. Criteria verified on a local stack (scratch SQLite, real `uvicorn`, `curl`, Playwright); the migration and triggers also on a throwaway Postgres 16 with plain SQL (request 12 #10). **Open:** the owner's demo (A8, waits for a deploy the owner asks for). **Not verified:** Postgres under a running `serve` (SQL level only), SMB timing, more than one instance, the full `uv run pytest` (owner; baseline 691) |

Full table with the built specs: [specs/README.md](docs/constitution/specs/README.md). What to pick up next: [unit-catalog.md](docs/roadmap/unit-catalog.md).

<!-- END GENERATED: spec-status -->

### What is settled (not derivable from spec status — read before proposing a change)

- **The hosted web app is the product; the org connection is the unit; all auth is hosted** — ADRs
  [0030](docs/decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md),
  [0031](docs/decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md),
  [0032](docs/decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md). The plugin /
  `agent-cli` is where **code is written** — our servers do all repo reading and non-code work
  against a per-run clone, a developer's Claude Code writes code and only submits
  ([ADR 0149](docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md),
  folded into [ADR 0015](docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md); built — unit R19);
  Claude Code is the only supported coding tool ([ADR 0252](docs/decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md)).
  Auth0 is the IdP ([ADR 0043](docs/decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md));
  there is no anonymous local path.
- **"Proven itself" = one org other than the author, connected and running**
  ([ADR 0033](docs/decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)) —
  **a marker, not a brake.** A real requirement from a signed org outranks the counter; speculative
  pull-forward still needs an ADR.
- **A baseline is derived current state, not an ideal reference**
  ([ADR 0034](docs/decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)),
  stored per section and versioned by content hash ([ADR 0047](docs/decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)),
  drafted by an input-gated LLM pass ([ADR 0048](docs/decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)).
  **Only a human decision ratifies** ([ADR 0035](docs/decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)):
  agent-derived sections are `observed` and can never be stale; a human signature records the version
  it was signed against, and *that* goes stale.
- **Persona slots are admin-assigned, not self-claimed** ([ADR 0037](docs/decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md),
  [0050](docs/decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md));
  coverage falls back to paid consultant, then admin-enabled auto ([ADR 0038](docs/decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)).
  The org role is binary `admin｜member`, gating config mutation only, and the admin is the first
  substitute approver ([ADR 0045](docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).
- **Staleness is surfaced, never enforced or auto-resolved; there is no blocking-edge budget**
  ([ADR 0039](docs/decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).
  **The Feature Dossier is the work object** for an existing product; greenfield gets a vision section
  ([ADR 0040](docs/decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)).
- **Each team is its own org; there are no sub-orgs** ([ADR 0067](docs/decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)).
  `org_id ≡ tenant_id` is the whole of tenancy. Two teams sharing a monorepo onboard it **twice**,
  into two isolated indexes — accepted, not a defect. No `team_id`, no nested orgs; no spec may
  assume hierarchy.
- **Observability is a connector family, push-triggered and pull-enriched — never polled**
  ([ADR 0068](docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)).
  `agent_core/integrations/observability/` = **unit A6**, built to Track C's adapter pattern (frozen
  dispatch, thin per-provider adapters, lazy SDK behind an extra, read-only by construction, one
  grep test; credentials federated-first via the `cloud_credentials` seam per
  [ADR 0079](docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md),
  `SecretResolver` fallback). Members: App Insights/Azure Monitor, CloudWatch, GCP Error
  Reporting, Supabase (**logs/errors only**), with Sentry/Datadog/PagerDuty/Opsgenie/New Relic
  first-class on demand. The monitoring tool **notifies**; a *bounded* enrichment query then fetches
  that incident's detail (same topology as [ADR 0059](docs/decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)).
  **Nothing here may run a periodic poller** — including A3's scheduled digest. **A6 is built**
  (spec phase-3/06, 2026-09-01; its Mode A is [ADR 0072](docs/decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md)
  — it ships no inbound receiver; the first alert route is A2's).
- **Private-repo onboarding clone auth is built** (unit X3, spec phase-b/29, 2026-09-01 —
  [ADR 0070](docs/decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)):
  one provider-agnostic git path, per-provider credential adapters GIT_ASKPASS-injected and never
  persisted. A live private-repo clone remains the one unverified step. Installing the App from the
  web app — one VyomGrid-owned App, per-connection installation id — is unit X1 (spec phase-b/38,
  [ADR 0127](docs/decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)/[0128](docs/decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md)).
- **Phases are retired as a plan** ([ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)) —
  work is the flat [unit catalog](docs/roadmap/unit-catalog.md). Phases 0/1/B/C specs are **review
  baselines** (retrospective records), not build instructions.
- **Azure, GCP and AWS are all first-class customer targets**
  ([ADR 0036](docs/decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)) — the
  deploy packaging gap must close for all three together. Separate from where *we* host (Azure).
- **The cloud adapters are two roles, and "cloud operations" is read-and-propose only**
  ([ADR 0057](docs/decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).
  *Role A* — the inbound webhook receiver (the GitHub handler, two trigger roles, both enqueue; the ADO ticket route was retired by [ADR 0226](docs/decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)) —
  is unit **R1** (packaging) + **R3** (move blocking I/O out of the request path — **built 2026-08-30**,
  spec phase-b/20 / [ADR 0059](docs/decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md):
  shared `_webhook_queue.enqueue_webhook_job`, push fan-out
  → `agent-cli reindex-push`). *Role B* — reaching
  an org's connected Azure/GCP/AWS — is the **Track C units R6–R17** (`deployment` stream, **built**):
  credentials are **federated, credential-free and read-only** ([ADR 0078](docs/decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md),
  [ADR 0079](docs/decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
  — the `cloud_credentials` seam, exercisable from the hosted worker), agents **propose** a change plan +
  exact commands and **never apply** a cloud mutation; the org's cloud IAM + an SRE/Ops gate are the
  controls. Extends `infra_audit` (Azure-only read) to GCP/AWS. Infrastructure / DevOps / SRE are the
  persona slots ([ADR 0061](docs/decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md),
  [0063](docs/decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)).
- **Six-agent closed loop, all code-complete:** Product Understanding → Change Impact → Incident
  Learning → Code Correction → Feature Planning → Feature Build (`agent_core/agents/`), with six
  matching skills in `claude_plugin/skills/`. `change-impact` / `code-correction` /
  `feature-planning` / `feature-build` run natively via deterministic no-LLM CLI helpers
  (`agent-cli context`, `plan-context`, `apply-patch`).
- **Codebase graph: one engine, not two.** `codebase-memory-mcp` indexes;
  `scripts/codebase_memory_to_codebase_map.py` projects it into `codebase-map.json`. graphify is
  deleted ([ADR 0010](docs/decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)).
- **Seams to respect:** every agent depends on the `LLMClient` protocol
  (`agent_core/models/client.py`), never a concrete client — provider choice is config-only
  (`agent_core/cli_config.py::load_config`). Storage swaps the same way via `agent_monitoring/db.py`.
  No agent logic may assume the `claude` CLI is present.
- **The vision's document layer is built as a fifteen-unit chain** — D1–D15, specs
  [phase-d/10](docs/constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)–[23](docs/constitution/specs/phase-d/23-the-work-request-and-its-kind/spec-plan.md)
  (2026-08-29 → 09-07), from the stored per-section baseline (D1) through **staleness
  propagation** (D3, [phase-d/12](docs/constitution/specs/phase-d/12-staleness-propagation/spec-plan.md)) and release sign-off (D4) to the product brain,
  packets, admission boundary and work requests (D8, D10–D15; [ADR 0092](docs/decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
  [ADRs 0099–0104](docs/decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)). phase-d/06's Feature Dossier
  ([ADR 0022](docs/decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)) was the first slice. **Authored section↔section
  correspondence is cut** ([ADR 0093](docs/decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md));
  `block_realizations` carries the realization edge at product scope. **Still absent:** drafting
  agents for sections 02/04/06/08/09, Security / Compliance and Customer Success / Marketing
  persona slots, and the join pointed at a customer's product (unit X1) — see
  [product-vision.md](docs/vision/product-vision.md) §9, reconciled 2026-09-07.

## 9. Conventions and session close

- Don't add tests unless asked (K7). Run the tests related to the change (`grep -rl <changed module> tests`, then `uv run pytest <those files>`); the whole suite only when the owner asks, and report the real result.
- **Don't commit or push without being asked** (K8).
- **Never create a branch — all work lands on `main`** (N18). Sessions run one at a time (§10),
  so there is nothing to isolate from, and a branch just strands work where the next session
  won't look. **This overrides the coding tool's own default of branching before committing on
  the default branch** — commit to `main` directly, once asked. If you genuinely think a branch
  is warranted, ask first.
- Status docs are dated ledgers — append a dated entry, don't rewrite history; never re-argue a
  decision there, link to `docs/decisions/`. **`direction-wedge.md` records changes of direction
  only** — what we decided to pursue or stop pursuing, and why; per-session build narration belongs
  in **one** of the implementation log or the stream ledger — not both
  ([ADR 0051](docs/decisions/0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md),
  narrowed by [ADR 0066](docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
- **Never hand-edit anything between `<!-- BEGIN/END GENERATED: … -->` markers.** Build status has
  one authored source — the spec-plan's `**Status:**` line — and `scripts/spec_status_rollup.py`
  renders it into `specs/README.md`, `not-built.md`, `unit-catalog.md` and §8 on Stop. The same
  script renders `architecture/09`'s **ADR index** from each ADR's own heading and `**Status:**`
  line ([ADR 0066](docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)) —
  to change a row there, edit the ADR. To change what a build-status table says, edit the Status
  line. `--check` exits non-zero on drift.
- ADRs are numbered sequentially and **kept current in place** (owner ruling 2026-10-18). When a later decision changes an earlier one, edit the earlier ADR's status line and body so it states the rule that holds today, and point to the ADR that changed it. Do not write an ADR only to cancel another. Git holds the old text. Never leave an ADR saying something a later ADR reversed.

**Before you end a session, close the loop — every session, including one that stopped mid-spec:**

1. Every doc section the `docs_sync` hook named is reconciled.
2. **Exactly one** dated diary entry is appended
   ([ADR 0066](docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)):
   in the spec lane `docs/status/<phase>-implementation-log.md`; in any other lane the stream
   ledger or the `docs/status/` sub-page that owns the topic. **Never both**, and never a
   `direction-wedge.md` line unless direction actually changed.
3. If a surface, contract, module edge, agent, skill, adapter, or env var changed, the matching row in
   `docs/constitution/product/map/` is updated.
4. If a decision was made, it lives in an ADR or a spec's *Verified Decisions* — not in prose.
5. Anything you could not verify is stated plainly, to the user and in the log.
6. Any owner statement made this session is a row in its request's `statements.md`. A request is
   marked accepted only by the owner, after seeing its scenario.


## 10. Where sessions run

Sessions run one at a time. A queue is fine; parallelism is not needed.
The why is [ADR 0029](docs/decisions/0029-app-sessions-restricted-to-docs-lane.md).

**Desktop app and mobile app: docs lane only.** From either app, run only
`/product-change` sessions and Mode A decision/synthesis work — anything that ends
at questions, ADRs, specs, or `docs/` edits. Never source under `agent_core/`,
`agent_monitoring/`, `cloud_deployment/`, `claude_plugin/`, `vscode_extension/`,
`scripts/`. Code lanes (`/tech-change`, Mode B) run in the local VS Code extension
only, where the graph and the docs-sync hooks are present. This is a hard line:
N17 already forbids code in discovery/synthesis; this extends it to say the apps
don't do the Code lane either. App sessions also never run `index_repository`.

**Streams.** Every session declares one of: `frontend-ux`, `agent-context`,
`deployment`, `stakeholder-sync`. It reads that stream's ledger
(`docs/status/<stream>.md`) and this file first. Streams do not share a session.
**It writes one diary entry, not two** ([ADR 0066](docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)):
a spec-lane session writes `docs/status/<phase>-implementation-log.md` and names its stream in
that entry; every other session writes the stream ledger.

**Queue.** [`docs/status/backlog.md`](docs/status/backlog.md) lists pending items in
order, each tagged with its stream. A session with no named task takes the top
unchecked item for its stream, does it, and checks it off.

**Async (app-initiated) sessions.** The codebase-memory graph and the docs-sync
hooks are absent in the cloud environment. Make the reasonable call on doc-shape
questions, record every assumption and open question in the stream ledger, keep
going, and end with a hand-off: branch name, what changed, what needs the user.
Still never emit code.


