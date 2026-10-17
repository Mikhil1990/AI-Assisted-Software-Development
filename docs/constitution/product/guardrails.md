# Guardrails — Always Do / Ask First / Never Do

The **behavioral half** of the Product Constitution. `product-rules.md` §6 carries a binding
summary; this file carries the full set with the rationale that makes each rule checkable.

Category meaning: **Always Do** = autopilot-safe, no confirmation needed. **Ask First** = do the
work, but surface the decision before it lands. **Never Do** = a boundary; if the task seems to
require it, stop and say so.

---

## Always Do

| # | Rule | Rationale |
|---|---|---|
| A1 | Query the graph before reading files — `search_graph(limit=…)`, `get_code_snippet`, `trace_path` | Precision and cost; `agent_core/cli/_main.py` is ~800 lines of argparse wiring |
| A2 | Read the doc slab that governs a file before editing it | `/tech-change` is **docs → code → docs**, never code first |
| A3 | Close a code change with **exactly one** dated entry in the right `docs/status/` file — the implementation log **or** the stream ledger, never both, and no `direction-wedge.md` line unless direction changed | The ledger is how "what's true today" stays true; three copies of one sitting is how doc churn outran code churn 1.6:1 ([ADR 0066](../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)) |
| A4 | Treat the `docs_sync` PostToolUse hook's section list as the reconcile set | It is derived from `.agent-docs-bridge.db`, not a guess |
| A5 | Extend an existing module before creating a file | [01-simplicity-guardrails](../01-simplicity-guardrails.md); a tiny feature that creates >5 files is a smell |
| A6 | Type against the `LLMClient` protocol (`agent_core/models/client.py`) | Provider choice must remain config-only ([ADR 0005](../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) |
| A7 | Import `agent_monitoring.db`; add store functions to `db.py`, `db_sqlite.py` **and** `db_postgres.py` together | The router re-exports names — a half-added function fails only at runtime, only on one backend |
| A8 | Keep deterministic scoring and LLM narrative separate | [ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md); a number the model invented is not a score |
| A9 | Keep `agent-cli context`, `plan-context`, `apply-patch` no-LLM and no-network | The plugin skills' whole design rests on this |
| A10 | Run the tests related to the change (`grep -rl <changed module> tests`, then `uv run pytest <those files>`); the whole suite only when the owner asks, and report the real result | External signal beats self-report (`coding-tool-prompt.md` §4) |
| A11 | Validate the plugin after touching it: `claude plugin validate --strict claude_plugin` | 0.4.0 currently passes; keep it passing |
| A12 | Match local convention — pydantic models for payloads, `cmd_*` + `add_parser` for CLI, one `SKILL.md` per skill | [05-repo-fit](../../archive/constitution/05-repo-fit.md) |
| A13 | Resolve secrets through `agent_core/secrets.py::SecretResolver` | One resolver spans env / AWS / GCP / Azure |
| A14 | Keep a human approval between an agent-authored patch and the repo | [ADR 0001](../../decisions/0001-dashboard-first-hitl-with-pr-sync.md), [0012](../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) |
| A15 | State assumptions explicitly in specs and reports rather than silently choosing | Fewer assumptions → less implementation drift |

---

## Ask First

| # | Rule | Rationale |
|---|---|---|
| K1 | Any change to a **seam** — `LLMClient`, `agent_monitoring/db.py`, the JSONL writer, `ContextBus`, `codebase_map` scoring, the webhook adapters, the plugin contract, the orchestrator | An ADR in [docs/decisions/](../../decisions/) is required; see `product-rules.md` §7 |
| K2 | Adding a dependency to `pyproject.toml`, or a new optional-extra group | Install surface is a product decision; extras today: `monitoring`, `supabase`, `aws-secrets`, `gcp-secrets`, `azure-secrets`, `dev` |
| K3 | Adding a new `agent-cli` subcommand or a new `/api/*` route family | Public contract, versioned by expectation if not by number |
| K4 | Bumping `claude_plugin/.claude-plugin/plugin.json` version | Distribution event |
| K5 | Editing a `SKILL.md` frontmatter `description` | It *is* the auto-trigger condition |
| K6 | Changing default model, provider, temperature, or token budget in `config/config.example.json` | Changes cost and output for every user |
| K7 | Adding tests | Repo convention: tests only when asked (running the existing suite is always fine) |
| K8 | Any `git commit`, `git push`, PR creation, or plugin publish | Repo convention: never unasked. The plugin has never been published |
| K9 | Touching another agent's prompt files under `agent_core/prompts/` | Prompt changes are behavior changes with no compiler to catch them |
| K10 | Loosening `agent_core/sandbox.py` limits (network, memory, cpu, timeout) | Security posture of every target-repo test run |
| K11 | Anything multi-tenant or RBAC-shaped | `tenant_registry.py` exists; RBAC/multi-tenant is explicitly **not built** |
| K12 | Adding a new cloud provider adapter or deploy packaging | GCP/AWS deploy packaging of the local package is unfinished, not abandoned |

---

## Never Do

| # | Rule | Rationale |
|---|---|---|
| N1 | Assume the `claude` CLI (or any interactive session) is present in agent logic | Agents must run headless in CI and serverless |
| N2 | Re-index the codebase graph through the CLI, or set `auto_index: true` | Several MCP servers, one SQLite DB, single writer — corruption risk |
| N3 | Hardcode a provider, model id, API key, token, or endpoint | Config-only swap is the architecture; secrets go through the resolver |
| N4 | Instantiate a concrete LLM client inside an agent | Breaks the protocol seam |
| N5 | Import `db_sqlite` / `db_postgres` outside `db.py` | Breaks the storage swap |
| N6 | Let a SQL failure break the JSONL write | JSONL is the source of truth ([ADR 0009](../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)) |
| N7 | Execute target-repo test commands outside `agent_core/sandbox.py` | Untrusted code |
| N8 | Auto-merge, auto-push, or self-approve an agent-authored patch; bypass the pre-apply HITL gate | The product promise. Rejection pushes back to the PR as a blocker ([ADR 0013](../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)) |
| N9 | Introduce a new service, datastore, queue, cache, broker, workflow engine, or framework without justification + ADR | [01-simplicity-guardrails](../01-simplicity-guardrails.md), [02-technology-decision-constitution](../../archive/constitution/02-technology-decision-constitution.md) |
| N10 | Create a parallel implementation of something that exists (a second HTTP client, a second graph engine, a second history log) | Anti-greenfield rule; graphify was deleted for exactly this ([ADR 0010](../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)) |
| N11 | Add speculative abstraction, DTO layers, or helper indirection without a second caller | Complexity heuristics |
| N12 | Rewrite or re-order **entries** in `docs/status/*`, or re-argue a decision there | Dated append-only ledgers; decisions live in `decisions/`. Narrowed by [ADR 0066](../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md): this protects dated *entries*, not superseded tables frozen inside an otherwise-live document — delete those, git holds the history |
| N13 | Leave an ADR stating a rule a later ADR reversed | ADRs are kept current in place (owner ruling 2026-10-18): edit the old ADR's status line and body, link the ADR that changed it; no cancel-only ADRs |
| N14 | Edit the core constitution files (`../00`–`../99`, `../coding-tool-prompt.md`) unless explicitly asked | They are the framework, not the product |
| N15 | Write `vision/` content as though it were built, or claim ⬜/⚠️ work as ✅ | Status legend is load-bearing |
| N16 | Commit secrets, tokens, `config/local.json`, or `data/*.db` contents | Security |
| N17 | Generate code in Discovery or Synthesis mode | Those modes stop at questions and specs |
| N18 | Create a git branch, or work anywhere but `main` | Single-maintainer repo, one session at a time (§10) — every commit lands on `main`. This **overrides** any coding-tool default that says to branch before committing on the default branch. Ask before deviating; never branch unasked |

---

## Escalation protocol

When a task appears to require a **Never Do** or an unresolved **Ask First**:

1. Stop before the boundary; do every part of the task that does not cross it.
2. Name the rule (`N9`), the evidence, and the smallest alternative that stays inside it.
3. If the user reaffirms, that is the decision — proceed, and record it as an ADR when the rule
   was seam-shaped (K1/N9).
