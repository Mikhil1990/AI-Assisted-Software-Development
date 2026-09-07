# Compounding Skills Handbook

Procedures for the tasks that recur in this repo. Each is written so it can be followed without
re-deriving context. Add a procedure here the second time you do something the same way; delete
one when the code makes it obsolete.

---

## S1 — Change code in this repo (`/tech-change`)

**Loop: docs → code → docs. Never code first.**

1. Route: find the governing doc slab ([knowledge-architecture.md](knowledge-architecture.md) §3–4) and read it.
2. Locate: [map/01-feature-map.md](map/01-feature-map.md) tells you which feature owns the file and what shares fate with it; then `search_graph(limit=15)` → `get_code_snippet` → `trace_path`. Read a whole file only to edit it.
3. Check reach: [map/02-module-graph.md](map/02-module-graph.md) fan-in table + `product-rules.md` §7. Seam touched → ADR required → **ask first** (K1).
3b. If a contract is involved (a `ContextBus` field, a DB column, `patch_data`, a CLI JSON shape), check its producer/consumer row in [map/04-data-contracts.md](map/04-data-contracts.md) before changing it.
4. Implement the smallest diff that works; extend, don't create.
5. Verify: `uv sync --extra dev --extra monitoring && uv run pytest`. Report the real result.
6. Reconcile every doc section the `docs_sync` hook named, and append a **dated** entry to the
   right `docs/status/` file. If you added a surface, contract, module edge, agent, skill, or env
   var, update the matching row in `map/` — same trigger list as Ask First.

---

## S2 — Change intent, not code (`/product-change`)

1. Decide the layer: scope/priority → `status/` or `roadmap/`; who-approves-what → `product/`;
   why → a new ADR in `decisions/`; long-term → `vision/`.
2. Write it in **one** place; other layers link to it.
3. Refresh the bridge index and `docs/README.md` routing if a new page appeared.
4. Never re-argue a decision inside `status/`.

---

## S3 — Add or modify an agent

1. Subclass `BaseAgent` in `agent_core/agents/<name>.py`; the only entry point is
   `execute(self, context: ContextBus) -> None`; take `llm_client: LLMClient` in `__init__`.
2. Read/write only through `ContextBus` fields; add a new field with a default.
3. Prompts: a `DEFAULT_SYSTEM_PROMPT` constant plus optional
   `agent_core/prompts/<agent>/{system.md,user_template.md}` overrides — the file wins if present.
   For the four native-loop agents (`change_impact`, `code_correction`, `feature_planning`,
   `feature_build`), the behavioural rules live in a delimited `SHARED_RULES` constant that
   `DEFAULT_SYSTEM_PROMPT` is composed from, and are rendered verbatim into the matching
   `claude_plugin/skills/*/SKILL.md` by `scripts/render_agent_rules.py` (ADR 0106). Edit
   `SHARED_RULES`, run `uv run python scripts/render_agent_rules.py --write`, commit both —
   never hand-edit the generated block, and never add a rule only to the skill file. `--check`
   runs on Stop.
4. Keep deterministic computation (scores, flags) in a module-level function, out of the prompt,
   and append it to the narrative rather than folding it in (`change_impact.py::format_deterministic_section`).
5. Add a `cmd_<name>` to the matching `agent_core/cli/<topic>.py` module (ADR 0088 — `cli`
   is a package; pick the topical module, or add one), and wire its `add_parser` +
   `set_defaults(func=cmd_<name>)` in `agent_core/cli/_main.py`; register per-agent config
   overrides in `config/config.example.json` under `llm.agents`.
6. Instrument the run so it reaches `agent_monitoring/history.py`.

---

## S4 — Add or change a plugin skill

1. One directory per skill: `claude_plugin/skills/<name>/SKILL.md`, frontmatter `name`,
   `description`, `disable-model-invocation`.
2. The `description` is the trigger contract — changing it changes when the skill fires (K5).
3. Prefer **native** execution: a deterministic `agent-cli` helper gathers context, and the
   calling session does the reasoning. Do not shell out to a nested `claude` subprocess — that
   loses the session's context and returns an opaque string.
4. State prerequisites explicitly (`codebase-map.json`, `constitution/product/product-rules.md`,
   `uv pip install -e .`).
5. For the four native-loop skills (`change-impact`, `code-correction`, `feature-planning`,
   `feature-build`), the agent's behavioural rules are a **generated block** between
   `<!-- BEGIN/END GENERATED: agent-rules <agent> -->` markers — authored in
   `agent_core/agents/<agent>.py::SHARED_RULES`, never here (ADR 0106). A rule change is an edit
   to that constant + `scripts/render_agent_rules.py --write`. The skill file still authors its
   own plumbing prose (which JSON field holds what) and output mechanics (section headings, file
   paths) outside the markers.
6. `claude plugin validate --strict claude_plugin`. Version bump = **ask first** (K4).

---

## S5 — Add a store function

Add it with an identical signature to **all three**: `agent_monitoring/db_sqlite.py`,
`agent_monitoring/db_postgres.py`, and the re-export lists in both branches of
`agent_monitoring/db.py`. Then exercise it under both backends
(`AGENT_MONITORING_DB_BACKEND=sqlite|postgres`). A name present in one branch only fails at
runtime, on one backend, far from the edit.

---

## S6 — Add an API route

Declare it inside the app factory `create_app` in `agent_monitoring/api/_app.py`
([ADR 0088](../../decisions/0088-a-large-surface-may-be-a-package-the-import-path-is-the-seam.md) split
the old `api.py` into a package; helpers moved to `_helpers.py`, routes stay in the factory pending
Layer B's `routes/<family>.py` APIRouter modules), in the matching family
(`/api/*` JSON, `/ui/*` form actions). Handler stays thin: parse → `db` / orchestrator → return.
No LLM calls, no git, no long work inside the request. A new route **family** is ask-first (K3).

---

## S7 — Onboard a target repository

`uv run agent-cli onboard-repo` (plain clone or `--repo-path`, isolated index). **Today:** hosted
onboarding does **not** commit files into their git — map and an optional starter `product-rules.md`
live on a throwaway clone / the connection. Guinea-pig `scripts/bootstrap_repo.py` is an internal
sandbox only (ADR 0056), not customer onboarding.

**Wanted:** a short repo-only file in **their git**, plus subscribe to a hosted product how-to and
brain — [future-activities.md](../../../vision/future-activities.md) D and F. Not built. This folder
still governs **this** platform only.

---

## S8 — Refresh the codebase graph

Only through the MCP `index_repository` tool, never the CLI, never while another session holds
the DB. Then re-project: `uv run python scripts/codebase_memory_to_codebase_map.py`. If
`manage_adr(mode="sections")` returns `[]`, a rebuild wiped the ADR digest — re-register a
condensed index of `docs/decisions/` through the MCP tool.

---

## S9 — Write a spec (Synthesis Mode)

Per [90-spec-synthesizer](../90-spec-synthesizer.md) / [99-execution-enforcement](../99-execution-enforcement.md):
a **Spec Plan** plus **Task Files**, broken into small testable segments with checkpoints. Carry
the constraints from this Product Constitution into the spec — the spec is the contract the
implementation phase is held to. Precise, countable evaluation criteria; an **Open Decisions**
table for anything unverified. Stop at the spec; do not implement.

---

## S10 — Verify (the Verifier)

Never accept self-report. Pull external signal: `uv run pytest` exit code and output,
`claude plugin validate --strict`, git status/diff, the actual JSON a CLI helper emits. Then run
a peer-critique pass against the spec's stated criteria before calling a checkpoint done.

---

## S11 — Add a cloud provider surface

Add a thin adapter under `cloud_deployment/agent_serverless/adapters/` that translates the
provider's request/response shape and delegates to the cloud-agnostic `GitHubWebhookHandler`.
Provider-specific code lives **only** in the adapter; shared behavior goes in the handler. Note
that `cloud_deployment/` has its own `pyproject.toml` and lockfile.
