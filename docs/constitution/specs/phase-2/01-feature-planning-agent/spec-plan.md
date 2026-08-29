# Spec Plan: Feature Planning Agent

**Phase:** 2 — AI-Powered Specs & Code Generation
**Case:** 4 — Product Manager Spec Engine (PBI → Technical Spec)
**Depends on:** Phase 1 Spec 01 (Product Understanding), Phase 0 Spec 03 (product constitution)
**Blocks:** [02-feature-build-agent](../02-feature-build-agent/spec-plan.md)
**Status:** `built` · 2026-08-16 · scoped narrower than Case 4 as originally written

---

## Problem

A ticket says "add saved payment methods." Turning that into something an agent can build
requires knowing what already exists, what the product's rules forbid, and which files will
have to change — i.e. exactly the context Product Understanding produces.

Case 4's original framing had a PM triggering this from a Jira/ADO webhook and approving the
result in a UI. The wedge deliberately builds the middle of that and not the ends: the agent
is real, the ticketing intake and approval UI are not.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Interrogate the Product Constitution when planning | ✅ Built | `agent_core/agents/feature_planning.py` |
| 2 | Output a spec plan **and** a task file | ✅ Built | Same two-artifact shape this specs tree uses |
| 3 | Deterministic scoped context, no-LLM, backing the native path | ✅ Built | `agent-cli plan-context` — PU scoped to known-related files, full `product-rules.md` as fallback |
| 4 | Native Claude Code skill | ✅ Built | `claude_plugin/skills/feature-planning/SKILL.md` |
| 5 | Headless/CI path | ✅ Built | `agent-cli plan` (subprocess, LLM-calling), mirroring `agent-cli impact` |
| 6 | Accept a real request **document**, not just a CLI string | ✅ Built | `--request-file <path>`, mutually exclusive with `--request`; the skill Reads the file directly |
| 7 | Progressive clarification rather than a huge questionnaire | 🟡 Partial | Stated as skill instruction; no enforced question budget |
| 8 | Ticket (Jira/ADO) as the input | ❌ Not built | Plain-language / document input only — see [03-ticketing-intake](../03-ticketing-intake/spec-plan.md) |
| 9 | "Approve and Build" UI | ❌ Not built | See [04-spec-approval-ui](../04-spec-approval-ui/spec-plan.md) |
| 10 | Dedicated automated tests | ❌ Not built | Exercised end-to-end with a stub `LLMClient` against a throwaway repo, 2026-08-16 |

---

## Functional Behavior

```
feature request (string or document)
  → agent-cli plan-context   (deterministic: PU scope + product rules, no model call)
  → planning reasoning       (native session, or agent-cli plan subprocess)
  → spec plan + task file written to the repo
  → handed to Feature Build
```

The `--request-file` addition is small but load-bearing: a PBI export or a written spec draft
is the realistic input, and forcing it into a shell argument was the thing making the feature
unusable on real work.

---

## Contracts

**Output artifacts** are the contract with Feature Build — a task file it can parse. This is
the narrow sense of "spec": one ticket's technical spec, *not* the persona-owned arc42
document set described in [vision/product-vision.md](../../../../vision/product-vision.md).
Same word, different scope; check which is meant before acting on either document.

---

## Risks & Open Questions

- No automated tests and never run against a real onboarded repo with a real model and a real
  `gh` push — the wiring is verified, the output quality is not.
- Plan quality depends entirely on `product-rules.md` being accurate for the target repo.
- "Progressive clarification" is an instruction, not a mechanism; nothing stops a 20-question
  interrogation.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Reuses `plan-context` rather than building a second context assembler |
| **Spec Synthesizer** | Output follows `constitution/90-spec-synthesizer.md`'s spec-plan + task-file shape |

---

## Success Criteria

- [x] Produces a spec plan and a task file from a plain-language request
- [x] Accepts a request document via `--request-file`
- [x] Deterministic context path makes no model call
- [ ] Run against a real onboarded repo with a real model
- [ ] Automated test coverage

---

## Review Notes

Check that `plan-context` really is LLM-free (it backs the native path's cost argument), and
that the produced task file is actually parseable by Feature Build — the two agents' contract
is a file format with no schema enforcing it.
