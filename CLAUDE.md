# CLAUDE.md — how a session runs here

Agent-platform monorepo: a six-agent SDLC loop shipped as a Claude Code plugin, plus a
monitoring/HITL backend. Python (`uv`), FastAPI, SQLite-or-Postgres, React/Vite SPA.

**This file is the entry point for every session.** It does not restate the docs — it routes you
into them and names the process you must follow. Read §1, pick your lane, then follow that lane's
document. Improvising a process instead of following one is the failure this file exists to stop.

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

**The session unit is one task file — not one spec.** Never more than one spec in a session, but a
spec is normally several sessions, and a task file may itself be split when its spec says so
(phase-d/01's task 01 is explicitly **two** sessions: Alembic adoption first, verified against the
baseline, *then* tables + scoping). Sizing a session to a whole spec is how a session ends with code
written and docs unreconciled. If the task file's Steps plainly exceed what you can implement *and
verify* in one sitting, say so at the start and propose the split — do not start and hope.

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
- **Only once no decision rows remain**, write `tasks/` files in dependency order, each with a
  **⚠️ Before you start** block, explicit **Steps**, and **measurable Evaluation Criteria** (exact
  counts, structural properties, named commands and expected output). Phase D spec 01's three task
  files are the template.
- **A task file states what was decided; it never re-opens it.** Never phrase a settled decision as a
  fork ("either use the migration tool that was chosen, or a one-off script") — offering a coding
  model the cheap branch of a closed decision guarantees the cheap branch. That is precisely how
  spec 01's first task draft failed.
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
3. **Record the test baseline before your first edit**: `uv sync --extra dev --extra monitoring && uv
   run pytest`. The spec's §Start here names the count expected at close-out (phase-d/01: **81
   passed**, 2026-08-23). If yours differs, say so before starting rather than absorbing it.
4. Implement in **small, testable segments matching the spec's checkpoints** — no monolithic dumps.
5. **Verify each checkpoint as you finish it** against the task file's Evaluation Criteria, with real
   signals (tests, linters, exit codes, terminal output). Do not start the next step until the
   current one's criteria are met.
6. **A closed decision is not a choice.** A struck-through *Decisions Required* row is closed; the
   rejected alternative is named in the linked ADR. Never re-open one, never take the cheaper branch.
7. **A seam requires an ADR** (§3.2 K1) — stop and raise it rather than editing through.
8. **Close the loop before the session ends** (§9): the dated `docs/status/` entry `/tech-change`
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
entry is written for a reader who has none. **Append; never rewrite an earlier entry.** Each one:

- **Date, spec, task file, and which Steps** of it are now done — by number, not by description.
- **Evaluation criteria: which are met and verified, and by what signal** (the command and its real
  output). Any criterion **not** verified, named individually, with why.
- **Test count before and after** (`uv run pytest`), so the next session inherits a true baseline
  rather than the one the spec recorded at close-out.
- **Files touched**, and any doc section reconciled or `map/` row updated.
- **Anything the user decided during the session** — plus where it was recorded (an ADR or the spec's
  *Verified Decisions*). A decision that lives only in the log is lost.
- **Exactly where the next session starts**, and what it must settle first.

### 2.4 Where the spec lane stands (2026-08-28; reconciled 2026-08-29)

**Phases are retired as a plan** ([ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)).
What to pick up next comes from the **[unit catalog](docs/roadmap/unit-catalog.md)** — a flat, unordered
set of independently startable units, each with its own done-condition. Every existing spec maps to a
unit there; specs are never renumbered. **Always confirm build status against
[specs/README.md](docs/constitution/specs/README.md)** — that table is the authority, this is the
summary.

- **Built:** phase-d **01, 02, 03, 04** (2026-08-23), **06, 07** (2026-08-24); phase-4 **01, 02, 03**
  (2026-08-25); phase-2 **04** (2026-08-24); phase-b **12** (unit P1 — anonymous local auth path
  retired, `app.vyomgrid.com` on Auth0, 2026-08-29); phase-b **13** (unit P2 — native skill runs reach
  run history, 2026-08-29); phase-b **10** (unit **S1** — org admin role: binary `admin｜member` on
  `org_members`, `_require_org_admin` on the six config-mutation routes + `PUT …/members/{user_id}`,
  `/me` per-org `role` field, minimal SPA gating; migration `0014`;
  [ADR 0045](docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
  2026-08-29); phase-b **11** (unit **P6** — cost/token/prompt-version telemetry: SDK real cost+tokens
  from `ResultMessage`, legacy tokens-only, native null + `POST /api/runs` passthrough; one `prompt_hash`
  per run over the four LLM-calling primaries' effective prompt; `GET /api/stats.total_cost_usd` +
  `RunDetail.tsx` line + Activity "Total spend"; Alembic `0016`; ADR 0046; `142 passed`; one live-model
  run still owed, 2026-08-29); phase-b **14** (unit **S2** — `approvals.assigned_to`, migration `0015`,
  populated for the three dossier persona gates from `dossiers.claims_json` + backfilled on claim,
  `GET /api/approvals?assigned_to=me`; no SPA change; `140 passed`, 2026-08-29); phase-d **10**
  `tasks/01` (incl. step 6a onboarding derivation of sections 01/03/12) + `tasks/03`
  (`BaselineDeriver` + input-gate, Alembic `0017`/`0018`) — unit **D1**, built and verified
  2026-08-29, `144 passed` ([ADR 0047](docs/decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) +
  [ADR 0048](docs/decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)).
  The dashboard-auth blocker is closed.
- **Mode B (buildable now): phase-d/10 `tasks/02`** (unit D1 — the one remaining D1 task: dossier
  derivation of sections 11/10, the `section_ratification` gate + invariant guard, the baseline read
  routes, the SPA "Baseline" panel); **phase-d/09 `tasks/03`** (unit P5 — the session-open trigger;
  [ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md);
  under active development in a separate session as of 2026-08-29).
- **phase-d/05 (unit P3) is built and verified** (2026-08-24; live-browser criteria 2026-08-26 via
  Playwright) — this file, `specs/README.md`, `runbook.md` and `unit-catalog.md` had listed it as
  open Mode A until reconciled 2026-08-29. **phase-d/09 (unit P5): `tasks/01`+`tasks/02` built and
  verified 2026-08-24, but the session machinery had no opener** — the same "infrastructure with no
  caller" shape as `phase-d/10` step 6. **D7–D10 closed 2026-08-29** ([ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)):
  a session binds 1:1 to a Feature Dossier; the digest is a two-stage write (deterministic at close +
  input-gated LLM re-draft job). `tasks/03` is Mode B. **Of Phase D specs 01–09, only P5's `tasks/03`
  is unbuilt (in progress in a separate session); D1 (`phase-d/10`) has one task left — `tasks/02`
  (its `tasks/01` and `tasks/03` were built and verified 2026-08-29, `144 passed`).** **phase-3/05 is built** (2026-08-24 — `specs/README.md` said otherwise until
  2026-08-28); **phase-3/04 is on hold**, and reopening it restarts Mode A at Decision 2.
- **Phase D's cut line is closed** ([#20](docs/vision/open-questions.md)) — the answer was not a cut line
  but the dissolution of the phase.
- Phases 0/1/B/C specs are **review baselines** (retrospective records of shipped code), not build
  instructions.
- **phase-d/06 built the first slice of the vision's document layer** — a Feature Dossier with
  blocking persona ratification ([ADR 0022](docs/decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)).
  Scoped to that one flow. No `Section` graph, no correspondence edges, no staleness propagation. If a
  request sounds like the document graph, read that ADR before assuming it's unbuilt or assuming it's built.

---

## 3. The Product Constitution — the workshop you load before writing

Two layers, both binding. The **core constitution** (`docs/constitution/00`–`99`,
`coding-tool-prompt.md`) says *how to ask and decide* and is product-neutral — **never edit it to make
a product rule fit** (N14). The **product constitution**
([docs/constitution/product/](docs/constitution/product/README.md)) says *what is true here*.

### 3.1 Load order

1. [guardrails.md](docs/constitution/product/guardrails.md) — adopt the boundaries before writing anything.
2. [product-rules.md](docs/constitution/product/product-rules.md) — layout, seams, change-impact hints (also the file `agent_core/context/codebase_map.py::ProductRules` parses).
3. [knowledge-architecture.md](docs/constitution/product/knowledge-architecture.md) — route to the doc slab you need.
4. [skills-handbook.md](docs/constitution/product/skills-handbook.md) — S1–S11, the procedure for a task you've done before.
5. [map/](docs/constitution/product/map/README.md) — the implementation graph: feature→file, module edges, runtime flows, data contracts, public surfaces. **Read before changing code**, and answer "what breaks if I touch this?" by joining its edge tables rather than grepping.

Rules live in 1–4; **wiring lives in `map/`**. Rules change rarely; the map changes whenever a
surface, contract, module edge, agent, skill, adapter, or env var does — that trigger list is exactly
the Ask-First list, so **if a change needed an ask, it needs a map edit.**

### 3.2 Guardrails — where the full list lives

The full Always Do / Ask First / Never Do table, with rationale, lives in
[guardrails.md](docs/constitution/product/guardrails.md) — that is the source of truth, load it
before writing anything. `product-rules.md` §6 carries a binding summary alongside it because
`agent_core/context/codebase_map.py::ProductRules` parses that file programmatically; this file does
not restate the table a third time, since nothing here parses it and a copy here would just be
another place for it to drift out of sync with `guardrails.md`.

**Always Do** = autopilot-safe. **Ask First** = do the work, surface the decision before it lands.
**Never Do** = a boundary; if the task requires it, stop and say so. The handful of rule IDs cited
elsewhere in this file — N2 (never re-index the graph from the CLI), K1 (a seam requires an ADR), K7
(ask before adding tests), K8 (ask before any commit/push/PR/publish), N14 (never edit the core
constitution unasked), N17 (never generate code in Discovery or Synthesis mode) — are the ones you'll
hit most often; the rest are in `guardrails.md`.

### 3.3 Escalation protocol

When a task appears to require a **Never Do** or an unresolved **Ask First**:

1. Stop before the boundary; **do every part of the task that does not cross it.**
2. Name the rule (`N9`), the evidence, and the smallest alternative that stays inside it.
3. If the user reaffirms, that is the decision — proceed, and record it as an ADR when the rule was
   seam-shaped (K1/N9).

---

## 4. The non-spec lanes

| The request is… | Skill | Loop |
|---|---|---|
| A change of intent — scope, priority, who approves, what's true today | `/product-change` | place it in the right layer → write it in **one** place → refresh the bridge index |
| A change to the code | `/tech-change` | **docs → code → docs**, never code first |

`/tech-change` is not advisory — it is S1 in the handbook: route to the governing doc slab and read
it → locate via `map/01-feature-map.md` then the graph → check reach via `map/02-module-graph.md`
fan-in and `product-rules.md` §7 (seam → ADR → ask) → check `map/04-data-contracts.md` if a contract
is involved → smallest diff that works → `uv sync --extra dev --extra monitoring && uv run pytest`
→ reconcile every doc section the hook named and append a dated `docs/status/` entry.

`/product-change` is S2: decide the layer (scope/priority → `status/` or `roadmap/`; who-approves-what
→ `product/`; why → a new ADR; long-term → `vision/`), write it once, link from the others, and
**never re-argue a decision inside `status/`.**

The `docs_sync` PostToolUse hook (`scripts/hooks/docs_sync_nudge.py`) names the doc sections bound to
each file you edit, from the Phase C bridge index (`.agent-docs-bridge.db`, rebuilt by
`scripts/hooks/docs_bridge_refresh.py` on Stop). **That list is the reconcile set, not a suggestion.**

Other recurring procedures are S3–S11 in the [skills handbook](docs/constitution/product/skills-handbook.md):
add/modify an agent (S3), a plugin skill (S4), a store function (S5), an API route (S6), onboard a
target repo (S7), refresh the graph (S8), write a spec (S9), verify (S10), add a cloud adapter (S11).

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
| The session queue / per-stream ledgers | [docs/status/backlog.md](docs/status/backlog.md); `docs/status/{frontend-ux,agent-context,deployment,stakeholder-sync}.md` (§10) |
| **What to pick up next** | [docs/roadmap/unit-catalog.md](docs/roadmap/unit-catalog.md) — the flat unit catalog that replaced the phases ([ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)) |
| What is specified, and its build status | [docs/constitution/specs/README.md](docs/constitution/specs/README.md) |
| What a spec is still waiting on | `docs/constitution/specs/<phase>/decisions-required.md` |
| Roadmap for one phase | `docs/roadmap/phase-*.md` (index: [implementation-plan.md](docs/roadmap/implementation-plan.md)) |
| How the system works (arc42) | [docs/architecture/](docs/architecture/01-introduction-and-goals.md) |
| What one agent does | [docs/architecture/blocks/](docs/architecture/blocks/README.md) |
| How the code is wired | [docs/constitution/product/map/](docs/constitution/product/map/README.md) |
| Why a design is the way it is | [docs/decisions/](docs/decisions/) (ADRs 0001–0029) |
| Who approves what | [docs/product/hitl-decision-model.md](docs/product/hitl-decision-model.md) |

`docs/README.md` is the full map. Prefer one sub-page over a whole ledger. **`docs/product/dashboard-spec.md`
is superseded** by Phase D's four-location navigation ([ADR 0018](docs/decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md))
— it is still the most detailed screen inventory in the repo, and must not be followed.

**Docs layering law** ([ADR 0004](docs/decisions/0004-docs-layered-by-volatility-and-audience.md)):
`architecture/` = how it works, links to status rather than inlining it · `product/` = who decides
what · `decisions/` = why, **append-only** · `status/` = what's true today, **dated ledgers** ·
`roadmap/` = what's next · `vision/` = where this ends up, never written as though built (when it
disagrees with `architecture/`, architecture wins) · `constitution/` = how to ask, decide, specify.

---

## 7. Code discovery — use the graph, then read narrowly

The repo is indexed in `codebase-memory-mcp` (project
`home-mikhil-shetty-Desktop-Files-sldcBuildingSoftware-AI-Assisted-Software-Development`,
~2.8k nodes / 7.7k edges). **Graph first, doc slab second, whole-file read last.** `auto_index` is
**false** and must stay false: several MCP servers run against one SQLite DB that tolerates a single
writer, so re-index only through the MCP `index_repository` tool, never the CLI, while a session is
open (N2, [ADR 0010](docs/decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)).

- `search_graph(query=..., limit=15)` — **always pass `limit`**; the default is 200 and costs ~1.6k
  tokens per call.
- `get_code_snippet(qualified_name)` — exact symbol source. Cheaper and more precise than reading the
  file; `agent_core/cli.py` is ~7.5k tokens whole.
- `trace_path(function_name, mode=calls|data_flow)` — call chains instead of repeated greps.
- `search_code(pattern, mode="compact", limit=10)` — graph-ranked grep when you need text.
- `get_architecture(aspects=["overview"])` — structure; skip `file_tree`.
- `manage_adr(mode="sections")` — the ADR digest. It is a **convenience copy**: a graph rebuild wipes
  it. If it returns `[]`, re-register a condensed index of `docs/decisions/` through the **MCP tool**.

`Read` a whole module only when you are about to edit it (and you must Read before editing).

**Docs live in the graph too** (129 `.md` files, ~1,055 `Section` nodes = every heading). Use them as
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

## 8. State of the world (2026-08-27 — don't re-derive this by reading the ledger)

- **The hosted web app is the product; the org connection is the unit; all auth is hosted** — ADRs
  [0030](docs/decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md),
  [0031](docs/decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md),
  [0032](docs/decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) (2026-08-27, together
  fully superseding ADR 0016). The plugin / `agent-cli` is the **execution runtime** (the hosted app
  never executes — ADR 0015) and is provisioned to an **organization**; coding tools are interchangeable
  executors, so nothing may be reachable through one vendor's plugin only. **Every surface, native skills
  included, signs in through the web app and reports its runs to the hosted backend** — no anonymous
  local path. **ADR 0032's item 1 is shipped (2026-08-29, phase-b/12 / unit P1):** the `local` no-login
  mode is deleted, Auth0 is the IdP ([ADR 0043](docs/decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)),
  and `app.vyomgrid.com` is cut over — anonymous `/api/*` → `401`. **ADR 0032's item 2 is shipped
  (2026-08-29, phase-b/13 / unit P2):** native skill runs report to a bearer-PAT `POST /api/runs` ingest
  endpoint via `agent-cli report-run` (fail-open `~/.agent-platform/spool/runs.jsonl`); all four native
  SKILL.md files end with a "report the run" step (plugin `0.5.0`). A native run reaches `GET /api/runs`
  with `deployment_model="native"` and `initiated_by` populated — verified end to end against a live
  local `agent-cli serve`. Cost/token capture for native runs stays with phase-b/11 / unit P6.
- **"Proven itself" = one org other than the author, connected and running**
  ([ADR 0033](docs/decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)).
  **Amended the same day: it is a marker, not a brake.** The intended direction is to sign an org and
  build what that org needs — a real requirement outranks the counter. Speculative pull-forward still
  needs an ADR; serving a signed customer does not.
- **A baseline is derived current state, not an ideal reference**
  ([ADR 0034](docs/decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)).
  Agents derive it per section from the existing product; greenfield starts thin and grows. Nobody
  authors a target architecture. **Only a human decision ratifies**
  ([ADR 0035](docs/decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)):
  agent-derived sections are `observed` and can never be stale; a human signature records the version it
  was signed against, and *that* is what goes stale. Each stakeholder holds a to-decide/decided queue and
  stays with a feature until it closes. **Persona slots are admin-assigned per feature from the org's
  people** ([ADR 0037](docs/decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) —
  **supersedes R3; RBAC and phase-b/10 are now required work**), display stays open to everyone, anyone
  may recommend, one person decides, and the decider is recorded. An uncovered slot falls back to a **paid
  consultant**, then to **admin-enabled auto** where a SOTA recommendation stands under a delegation the
  admin signed — the admin is the ratifying human, so ADR 0035 holds
  ([ADR 0038](docs/decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)).
  **Amended by [ADR 0045](docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
  (2026-08-29, unit S1 decisions):** the org role is binary `admin｜member` on `org_members`; admin gates
  org-config mutation routes only (reads + approval resolve/reject stay member-open — S3's call); an
  org's first admin is its earliest member; the admin is also the **first substitute approver** (tier 1b,
  before consultant/auto), recorded now and built by S3/S6. **`phase-b/10` (unit S1) is built
  2026-08-29** — `tasks/01`–`03`, `137 passed`; the substitute-approver capability is recorded only,
  no enforcement yet (S3/S6). **`phase-b/14` (unit S2) is built 2026-08-29** — `approvals.assigned_to`
  (migration `0015`), populated for the three dossier persona gates from `dossiers.claims_json` at
  creation + backfilled on `POST /api/dossiers/{id}/claim`; `GET /api/approvals?assigned_to=me` filters
  to the caller (`140 passed`). No SPA change, no oversight-of-another's-queue view (deferred).
  Consequences: `assigned_to` and `ratified_against_version` are required, recommendations are a new
  record type, and **[#16](docs/vision/open-questions.md)'s blocking-edge *budget* is the highest-priority
  open question** (its deadlock half is now answered).
- **Azure, GCP and AWS are all first-class customer targets**
  ([ADR 0036](docs/decisions/0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md)). Adapters
  exist for all three over one handler; the **deploy packaging gap must close for all three together**.
  Separate question from where *we* host (Azure).
- **Six-agent closed loop, all code-complete:** Product Understanding → Change Impact → Incident
  Learning → Code Correction → Feature Planning → Feature Build (`agent_core/agents/`). Six matching
  skills in `claude_plugin/skills/` (plugin 0.4.0, `claude plugin validate --strict` passes).
  `change-impact`/`code-correction`/`feature-planning`/`feature-build` run natively in the calling
  session using deterministic no-LLM CLI helpers (`agent-cli context`, `plan-context`, `apply-patch`).
- **Also built:** Phase B v1 (run history + approval inbox + pre-apply HITL gate) and the React SPA at
  `/app` (the Jinja2 UI is retired — [ADR 0021](docs/decisions/0021-retire-server-rendered-ui-spa-only.md));
  Postgres/Supabase backend router; Azure/GCP/AWS webhook adapters over one cloud-agnostic
  `GitHubWebhookHandler`; job queue/orchestrator; sandboxed test runner; secret resolver; VS Code
  extension; Confluence/Notion/Slack connectors.
- **Phase D mostly shipped (2026-08-23/24):** hosted auth + orgs + repo connections, agent registry,
  actor-chain attribution, the four-location workspace shell, onboarding, and VS Code surface parity.
  **Auth on the monitoring API is built** (cookie for web, revocable PAT for the IDE —
  [ADR 0020](docs/decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)); since
  phase-b/12 (2026-08-29) there is no `AGENT_MONITORING_AUTH_MODE` — OIDC is the only path and the
  app refuses to boot without it.
- **Phase 4 shipped (2026-08-25):** compliance/architecture audit, infra digest (incl. Azure live
  query), and the scheduled audit runner. **Three things now submit to the job queue automatically** —
  the ADO ticketing webhook, `SchedulerLoop`'s cron, and the GitHub PR webhook
  ([ADRs 0024](docs/decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md), [0026](docs/decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)).
- **The first slice of the vision's document layer is built (2026-08-24):** phase-d/06's **Feature
  Dossier** — a change set amending baseline sections 01/03/12/11/10, with five **blocking persona
  ratification gates** and an `approvals.persona` column
  ([ADR 0022](docs/decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)).
  Scoped to that one flow. **Partly built (unit D1, 2026-08-29):** a stored, per-section, content-hash-
  versioned `baseline_sections` table with an input-gated `BaselineDeriver` LLM pass, wired into
  org-scoped onboarding for arc42 sections 01/03/12 (`phase-d/10` `tasks/01` + `tasks/03`, Alembic
  `0017`/`0018`, ADRs 0047 + 0048). **Still not built:** dossier derivation of sections 11/10, the
  `section_ratification` gate, the baseline read API and SPA panel (`phase-d/10` `tasks/02`);
  correspondence edges; **staleness propagation** (the "staleness indicator" that shipped is a
  codebase-map freshness flag); anything for the after-the-code half of
  [product-vision.md](docs/vision/product-vision.md) §1.
- **Specs now cover every phase** (0, 1, 2, 3, 4, B, C, D) — [specs/README.md](docs/constitution/specs/README.md).
  Phases 0/1/B/C are review baselines; Phase D and Phases 2–4 are build specs. See §2.4 for what is
  actually buildable today.
- **Product Constitution written 2026-08-22** under `docs/constitution/product/` (rules + guardrails +
  skills handbook + the five-file implementation map) — §3.
- **Not built:** plugin never published; ticketing (Jira/Linear — ADO is built); live incident
  ingestion (PagerDuty/Sentry); Fireworks-vs-Claude side-by-side evals; GCP/AWS deploy packaging of
  the local package; phase-3/04 (on hold); **phase-d/09 `tasks/03`** (unit P5 — the session-open
  trigger, Mode B, [ADR 0049](docs/decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md);
  under active development in a separate session as of 2026-08-29); **phase-d/10 `tasks/02`** (unit D1
  — the one remaining D1 task; `tasks/01` + `tasks/03` built 2026-08-29, `144 passed`).
  **Reconciled 2026-08-29: phase-d/05 (fleet view, unit P3) and phase-d/08 `tasks/02` (digest + PR
  rejection write-back, unit P4) are built and verified** — this line had listed them as unbuilt
  while their spec Status lines and the Phase D implementation log recorded them complete (P4 on
  2026-08-24, P3 verified 2026-08-26). **phase-d/09 (unit P5) `tasks/01`+`tasks/02` are built
  (2026-08-24); its `tasks/03` — the session-open trigger the first two tasks lacked — is not.**
  **Corrected 2026-08-28: phase-3/05 is built.**
- **Phases are retired; work is a flat catalog of units** ([ADR 0041](docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md),
  2026-08-28 — closes [#20](docs/vision/open-questions.md)). The eight phases sat on two orthogonal axes
  (0–4 SKU-shaped, B/C/D layer-shaped), so no phase was independently schedulable and Phase D grew larger
  than 0, B and C combined. [unit-catalog.md](docs/roadmap/unit-catalog.md) holds 28 units across six
  navigational tracks with **no order**: 23 startable cold, 5 in four declared chains. Two decisions landed with
  it — [ADR 0039](docs/decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
  (**no blocking-edge budget, no deadlock mechanism**; staleness is surfaced, never enforced or
  auto-resolved — closes [#16](docs/vision/open-questions.md) and unblocks staleness propagation) and
  [ADR 0040](docs/decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
  (**the Feature Dossier is the work object for an existing product; greenfield gets a vision section** —
  closes [#22](docs/vision/open-questions.md)).
- **Codebase graph:** one engine, not two. `codebase-memory-mcp` indexes the repo;
  `scripts/codebase_memory_to_codebase_map.py` projects that graph into `codebase-map.json`. graphify
  is deleted — ADR 0010.
- **Seams to respect:** every agent depends on the `LLMClient` protocol
  (`agent_core/models/client.py`), never a concrete client — provider choice is config-only
  (`agent_core/cli_config.py::load_config`, per-agent overrides supported). Storage swaps the same way
  via `agent_monitoring/db.py`. No agent logic may assume the `claude` CLI is present.

---

## 9. Conventions and session close

- Don't add tests unless asked (K7); do run the existing suite:
  `uv sync --extra dev --extra monitoring && uv run pytest`, and report the real result.
- **Don't commit or push without being asked** (K8).
- Status docs are dated ledgers — append a dated entry, don't rewrite history; never re-argue a
  decision there, link to `docs/decisions/`.
- ADRs are append-only and numbered sequentially — supersede, never edit a decision.

**Before you end a session, close the loop — every session, including one that stopped mid-spec:**

1. Every doc section the `docs_sync` hook named is reconciled.
2. A dated entry is appended to the right `docs/status/` file — and, in the spec lane, to
   `docs/status/<phase>-implementation-log.md`.
3. If a surface, contract, module edge, agent, skill, adapter, or env var changed, the matching row in
   `docs/constitution/product/map/` is updated.
4. If a decision was made, it lives in an ADR or a spec's *Verified Decisions* — not in prose.
5. Anything you could not verify is stated plainly, to the user and in the log.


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
(`docs/status/<stream>.md`) and this file first, and appends a dated entry there
before it ends. Streams do not share a session.

**Queue.** [`docs/status/backlog.md`](docs/status/backlog.md) lists pending items in
order, each tagged with its stream. A session with no named task takes the top
unchecked item for its stream, does it, and checks it off.

**Async (app-initiated) sessions.** The codebase-memory graph and the docs-sync
hooks are absent in the cloud environment. Make the reasonable call on doc-shape
questions, record every assumption and open question in the stream ledger, keep
going, and end with a hand-off: branch name, what changed, what needs the user.
Still never emit code.


