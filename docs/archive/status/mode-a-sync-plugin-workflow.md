# Mode A prompt — Sync the Claude-plugin execution runtime with the modular work-kind + persona workflow (D14 + D11 tasks/03)

> **How to use this file.** This is a **Mode A** session prompt (CLAUDE.md §2.2 — Decision & Task
> Synthesis, Constitutional Synthesis Mode). A Mode A session **ends at ADRs, Verified Decisions and
> `tasks/` files — it never writes code** (N17). Paste the block under *Prompt* verbatim into a session
> running in the local VS Code extension (Code lane), on `main`, one session at a time. The session
> must follow the spec-lane process in CLAUDE.md §2.2 exactly; this prompt supplies the scope and the
> open decisions it must interrogate, nothing more.

---

## Prompt

You are opening a **Mode A — Decision & Task Synthesis** session (CLAUDE.md §2.2, Constitutional
Synthesis Mode). Scope: **unit D14 — "One execution model per agent"**, **plus** the D11 gap its
`tasks/03` names (threading packet admission through the plugin's native-skill path). The goal, in the
user's words, is to **properly sync the two ends' output** now that the loop is modular around **work
kinds (`feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance` + `other`)
seeded into a computed persona set** (D10–D15).

**No code this session.** You end at: a decision on the execution-model target, a decision on how the
plugin reaches the same fail-closed packet-admission validation, any ADRs those decisions require, and
`tasks/` files under a new spec. If you find yourself about to edit a `SKILL.md` or an agent, stop.

### What is already true — read before you interrogate (verified 2026-09-07, pytest 653)

- **The web-app side is the product** (ADR 0030); the plugin/`agent-cli` is the **execution runtime**
  (ADR 0015 — the hosted app never executes). Org connection is the unit (ADR 0031).
- **The loop is now modular around work kinds + personas:**
  - Any persona raises a free-text **work request with a kind label** (D15 / ADR 0104), landing on the
    existing `level_1_decision` approval — never a new stop (ADR 0094 §7's two-touchpoint cap holds).
  - `compute_required_personas` takes the kind + write-up as **two seed inputs** (a seed, never a
    kind→persona lookup table — ADR 0104 §2), computes an **over-inclusive** set, and a named human
    ratifies it at level-1 (ADR 0100 §1/§3). Every persona gate is conditional on that ratified set.
  - The **admission boundary** is `agent_monitoring/packet_types.py::verify_packet_wiring()` and
    `agent_core/packet_admission.py::require_admitted_packet` — fail-closed (D11/D13, ADRs 0101/0103).
    "Nothing skipped" is grep-provable against the ratified set.
  - **Decision verbs** kill / hold / recycle / approve-with-conditions + advisory RICE (D12 / ADR 0102).
- **The plugin/runtime surface today** (plugin-packaging.md, 2026-08-30 → 2026-09-06):
  - Six SDLC skills code-complete in `claude_plugin/skills/`; native no-LLM helpers `agent-cli context /
    plan-context / apply-patch`; packet upload + `admit-packet`; `report-run` → `POST /api/runs`.
  - D11 made `agent-cli build` **fail-closed** on a signed `feature_spec` packet; the plugin's
    `feature-build` skill does **not** call `agent-cli build` — it runs `plan-context` / `apply-patch`
    natively, so **_`tasks/03` (threading the packet id through the native-skill path so the plugin
    reaches the same validation function) is still a named gap_**. It may move a seam.
- **The finding that is D14:** the plugin's native skills invoke **no `agent_core` agent** — a
  deterministic CLI step gathers data and the coding-tool conversation reasons; `agent-cli plan/build`
  run the agents as subprocesses behind an `LLMClient`. **Two execution models, no shared reasoning
  path**, and nothing enforces that a prompt and a `SKILL.md` agree. Named in ADR 0101 §3, left
  unresolved by ADR 0103 §8, catalogued as "needs its own Mode A; not urgent."

### The open decisions this session must drive to a close

Interrogate these **progressively, grounded in repo evidence** — do not dump a questionnaire. Reuse
prior answers (ADRs 0069, 0030, 0031, 0101/0103, 0104, 0100), challenge contradictions, and name the
option you recommend and why. A decision already carried by an ADR is closed — do not re-ask it.

1. **Which execution model is the target?** Native-reasoning skills with deterministic helpers, or
   subprocess agents behind `LLMClient`? This is the axis on which "both ends output the same thing"
   is won or lost. Consider the cost being carried (duplicated *behaviour*, not a bypassable gate).
2. **What happens to the agent prompt classes under ADR 0069** (LLM routing per workload class,
   Fireworks serves everything but code generation) if the native path wins?
3. **Does ADR 0031's tool-agnosticism survive a target that assumes a coding tool's conversation?**
   The plugin is a support surface; org connection is the unit; coding tools are interchangeable.
4. **How does the plugin reach the same fail-closed packet-admission validation** (D11 `tasks/03`) —
   the seam it may need to move, and the ADR that moving a seam requires (K1).
5. **How do the work-kind seed plus the ratified persona set shape what the plugin feeds the web app**:
   which approvals open, which packet is required per persona gate, and how `report-run` /
   ratification/staleness line the two ends' output up. This is the user's "connect it to persona" ask.

### What you must produce — in exact dependency order

- The **decisions** above as rows struck from the new spec's *Decisions Required Before
  Implementation*, restated in *Verified Decisions*, and (for seam-shaped / product-shape answers) as
  new **ADRs** in `docs/decisions/` (next free numbers; ADR index and `direction-wedge.md` updated).
- A **new spec plan** under `docs/constitution/specs/` that owns this unit (`SKILL`-shaped, D14 +
  D11-tasks/03), **`tasks/` files in dependency order**, each: ⚠️ Before you start, explicit Steps,
  and **measurable Evaluation Criteria** (named commands + expected output — e.g. a transcript showing
  the plugin's native `feature-build` path and the subprocess `agent-cli build` path reaching the
  *same* `require_admitted_packet` refusal). **A task file states a decision; it never re-opens one.**
- End by flipping the spec's **Status** line to *decisions closed <date>; ready to schedule* and adding
  its §Start here. **Stop. Do not implement.**

### Guardrails you are bound by

- **Never generate code** (N17). **A seam requires an ADR** (K1). **Don't add tests in this session**
  (K7). **Don't commit/push unless asked** (K8). **Never create a branch** (N18).
- Verify every checkpoint with **external signal** (CLAUDE.md §5), never self-report.
- If the work leads into another spec (e.g. A4 auto-eval gate, or a packaging/release recut under
  R2), stop and say so rather than answering its open decisions in passing.
- Sessions run one at a time (CLAUDE.md §10). Stream: `agent-context`.
