# Audit brief — is the A/B deployment switch handled in EVERY workflow?

**Hand this file to the coding tool in REVIEW MODE. Scope: review only — no code changes.**
Output is a findings report (format in §6), written to `deployment-model-workflow-audit-report.md`.

## 0. Why this audit exists

The product has two operating modes, decided per org by `org_runtime_config.deployment_model`:

- **Mode A — "Your infrastructure":** the org connected our plugin. Personas work in **Claude
  Code on their own machines**; *their* tokens pay; the plugin/CLI is the executor; results and
  text sync back to the hosted web app (machine → web app). VyomGrid pays ~zero execution cost.
- **Mode B — "VyomGrid-hosted":** app-only org. Personas press buttons in the hosted web app
  (often on a phone); **all agent execution runs on VyomGrid's hosted infra, at our token cost**
  (light non-code model passes on Fireworks — ADR 0069).

A review of the Product tab found `deployment_model` mishandled at the *front door* (it was
asked as a questionnaire question instead of derived from plugin presence — see
`deployment-model-fix-brief.md`, which implements that fix separately; **that fix is assumed
done or in progress — audit the whole system, not just the onboarding surface**).

The owner's worry, which this audit must settle: **if the front door got it wrong, where else
did the switch get ignored, hardcoded, or half-wired?** For every workflow in the product:
does the switch actually change behavior, is Mode A given proper context through the plugin,
and is Mode B fully self-sufficient on hosted infra?

## 1. Ground rules for the audit

- **Read before tracing:** `docs/constitution/product/map/README.md` (then `01-feature-map`,
  `02-module-graph`, `05-surface-map`), and the ADRs that define the two roles:
  **0030** (hosted web app is the product; plugin is support surface), **0031** (org connection
  is the unit; coding tools are tool-agnostic means; nothing may assume the `claude` CLI),
  **0065** (hosted org is the tenant; runtime routing config served from hosted DB),
  **0070** (repo access local-first; local mode enqueues no job — marks reindex awaited from
  the runtime), **0044** (native skill runs report through `POST /api/runs`),
  **0059** (webhooks enqueue payload-only; enrichment runs in the worker),
  **0057** (cloud ops is read-and-propose), **0015** (hosted app never executes).
  Where code contradicts an ADR, that is a finding; where an ADR *itself* never considered the
  A/B split for a flow, that is also a finding (mark it `adr-gap`).
- **The two lenses, applied to every workflow below:**
  - **Lens A (plugin/Claude Code path):** when the org is Mode A, what *actually* executes this
    workflow on the customer's machine? Does the plugin/CLI receive the **context it needs**
    (dossier, packets, baseline sections, block/seam rows, repo profile materialized at
    `.sdlc-agent/AGENTS.md`, build/test commands, seam contracts) — through which channel, and
    is anything that channel needs hosted-only (a hosted worker, Fireworks credentials, a
    server-side file path, a job queue that only exists on our side)?
  - **Lens B (hosted path):** when the org is Mode B, is this workflow fully managed on hosted
    infra — the hosted worker pool, federated credentials via the `cloud_credentials` seam,
    LLM via the `LLMClient` protocol — with no silent dependency on a local plugin or CLI being
    present?
- **A finding must carry evidence:** file:line for every claim, plus the command or trace that
  showed it. No self-report — paste the grep/trace output fragments.

## 2. Workflow inventory — audit ALL of these, none may be skipped

For each: state where the mode is read (or *should* be and isn't), then apply both lenses.

1. **PR review on push (GitHub App webhook)** — `cloud_deployment/agent_serverless/adapters/azure_functions.py:92`
   skips when `deployment_model == "A"`. Verify: is the skip correct and *complete*? In Mode A
   does the developer get told to run `agent-cli review --pr-url` locally (a PR comment /
   check-run nudge), or does the push silently produce nothing? Same for the **Azure DevOps
   webhook** and the **plain push fan-out** (`enqueue_webhook_job` → `reindex-push`).
2. **Model A on-demand review** (`agent-cli review --pr-url`) and **Model A composite GitHub
   Action** — ADR 0056's four-shapes table. Do these paths read the org's mode at all, or do
   they work "outside" the switch? Which is intended?
3. **The six-agent loop** (`agent_core/agents/`: Product Understanding → Change Impact →
   Incident Learning → Code Correction → Feature Planning → Feature Build), driven natively via
   the no-LLM CLI helpers (`agent-cli context`, `plan-context`, `apply-patch`) — in Mode A these
   run inside Claude Code. Does each agent skill in `claude_plugin/skills/` hand Claude Code
   everything it needs (context bus inputs, dossier, packets, seam contracts), and does every
   result find its way back (`report-run`, spool → flush, packet/dossier writes)? Name the sync
   channel per agent and any that only work hosted.
4. **Onboarding / first read / reindex** — `enqueue_reindex_job` returns `None` for local
   connections and marks "awaited from runtime" (`_mark_reindex_awaited_from_runtime`). Trace
   what happens next in Mode A: who runs the map build, what triggers the AI-led interview
   (which is a hosted model pass — whose tokens?), and whether the org's checklist honestly
   shows the waiting state.
5. **AI-led understanding passes on the hosted side** — baseline derivation (ADR 0048's
   input-gated LLM pass), question writing (the interview), section redrafts. These run on
   *our* Fireworks tokens even for a Mode A org. Confirm each pass is light/non-code per the
   cost split, or flag it as a cost-model violation.
6. **Job queue & scheduler** (`jobs` table, hosted worker pool, `schedules`): a queued job for a
   Mode A org — should the hosted worker execute it, or refuse/defer to the runtime? What
   happens today for every job action (`impact-pr`, reindex, understand, …)? Pay attention to
   scheduled jobs firing for Mode A orgs with no runtime listening.
7. **Approvals / gates / the phone path** — approve/reject, section ratification, dossier gates,
   `seam_change`, drift checks. These are app-side by design (mode-independent). Verify no gate
   *completion* silently assumes the next execution step runs hosted (e.g. auto-enqueues a job
   for a Mode A org).
8. **Cloud operations (Track C, R6–R17)** — infra audit / propose-only paths. Read-only and
   credential-federated by ADR 0078/0079. Check the mode plays no role here (it shouldn't) and
   that neither lens changes the propose-never-apply rule.
9. **Incident ingestion & observability enrichment (A6, A2)** — push-triggered notify, bounded
   pull enrichment. Whose infra receives the webhook in Mode A? Does the connector family
   assume a hosted receiver that a Mode A org doesn't have?
10. **Native run reporting & the spool** (`agent-cli report-run`, `~/.agent-platform/spool/`)
    — the Mode A "machine → web app" channel. Verify offline spool/flush behavior, org/token
    binding, and that *all* Mode-A-executed work (not just `review`) reports through it.
11. **Context provisioning surface** — `agent-cli context` / `plan-context`, repo profile
    materialization (`.sdlc-agent/AGENTS.md`), packets (ADRs 0099–0104). In Mode A, is the
    full brain (blocks, seams, consumers, how-to) reachable **from the customer's machine**, or
    only from inside the hosted app? Anything the plugin cannot fetch is a Mode A context gap.

## 3. Cross-cutting checks (run these regardless of workflow)

- `grep -rn "deployment_model"` across `agent_core/ agent_monitoring/ cloud_deployment/
  claude_plugin/ vscode_extension/` — for every hit, classify: **reads the switch (good)**,
  **stamps/sets it**, **ignores it where it shouldn't**, or **hardcodes a mode assumption**.
- Find silent defaults: every place that falls back to `"B"` (or `"A"`) when the config is
  missing — is the default honest for that org's actual setup?
- Plugin↔hosted contract: list every HTTP call the plugin/CLI can make into the hosted app and
  every push the hosted app can make toward a runtime. Mode A must be servable with the first
  list alone; anything that needs the second list in Mode A is a finding.
- Local-dev vs hosted dual source (`config/tenants.json` vs hosted DB, ADR 0065 P7): confirm
  the mode reads consistently through `TenantRegistry` on both paths.

## 4. Known context to carry in (from the earlier review)

- The front-door fix (derive the mode from plugin presence, never ask) is being implemented per
  `deployment-model-fix-brief.md` — audit the *rest* of the system against that same principle:
  the mode is **derived state, and every workflow must consume it, not re-derive or ignore it**.
- Test coverage on these paths is thin (Product.tsx had none; tests were deferred by the owner
  on U5). Do not propose building tests — that is a separate decision (K7). Report coverage gaps
  as findings only.
- Everything the audit cannot verify by reading (runtime behavior, real webhooks), list under
  **Unverified** with the exact reason — never mark it pass.

## 5. Constraints

- Review only. No code changes, no commits, no branches.
- Do not re-open the settled decisions in `deployment-model-fix-brief.md` §3 — audit against them.
- Follow the repo's session rules (read `CLAUDE.md` §1/§7 first; graph-first discovery where
  available; never read answers from `docs/archive/`).

## 6. Report format (`deployment-model-workflow-audit-report.md`)

1. **Verdict table** — one row per workflow (§2's 11 items): Mode A behaves correctly?
   Mode B behaves correctly? Context provisioned to Claude Code? Evidence anchor.
2. **Findings** — each with: workflow, lens (A/B), severity
   (`breaks-silently` / `wrong-cost-model` / `context-gap` / `adr-gap` / `cosmetic`),
   file:line evidence, and the smallest fix that stays inside existing ADRs.
3. **ADR gaps** — flows where *no* ADR ever considered the A/B split (these need decisions,
   not code — Mode A of this repo's process, not a patch).
4. **Unverified** — what could not be confirmed by reading, and why.
5. **One-sentence verdict** — is the switch load-bearing everywhere it must be, or has the
   system been quietly assuming Mode B?
