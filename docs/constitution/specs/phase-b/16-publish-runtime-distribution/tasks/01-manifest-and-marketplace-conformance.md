# Task 01: Manifest & Marketplace Conformance

**Spec:** [Publish the Runtime Distribution](../spec-plan.md) — Implementation Plan steps 1–4
**Depends on:** nothing. First task of the spec.
**Decisions:** all closed — [ADR 0052](../../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §1 (private marketplace), VD6 (name stays `sdlc-agent-loop`), VD7 (`--strict` conformance is mechanical).

---

## ⚠️ Before you start — address these first

1. **“Publish” is a private, org-scoped marketplace — not a public repo.** Do **not** create a
   public GitHub repo, submit to `claude-community`, flip the monorepo visibility, or set `license`
   to an open-source SPDX id. If your plan includes any of those, you have taken the branch
   [ADR 0052](../../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)
   rejected — stop and re-read § Rejected alternatives.

2. **Run the validator before you edit anything.** `claude plugin validate --strict claude_plugin/`
   — the installed CLI is the authority on what `--strict` requires. Fix exactly what it reports;
   do not pre-emptively add fields it does not ask for.

3. **`claude_plugin/` stays the source of truth.** The marketplace manifest carries metadata and a
   pinned reference, never a copy of the six `SKILL.md` files.

4. **This task expects no Python change.** `uv run pytest` after should equal before (baseline: 145,
   confirm yours — two parallel sessions may have shifted it).

5. **Ask the user where the marketplace repo lives** if it is not obvious from the environment: a
   dedicated private repo, or a `marketplace/` path published from an existing private repo. Either
   is ADR-compatible as long as plugin **source** stays access-gated. Do not invent a public one.

---

## Steps

1. **Baseline the validator.** Run `claude plugin validate --strict claude_plugin/` and paste the
   full output into your working notes. Also run it without `--strict` to see the warning/error
   split.

2. **Fix `claude_plugin/.claude-plugin/plugin.json`** until `--strict` exits `0`:
   - `license` → a valid SPDX expression for proprietary code (e.g. `LicenseRef-Proprietary`).
     Not `UNLICENSED` (not SPDX-valid), not an open-source id.
   - `repository` / `author` → whatever shape `--strict` accepts (string vs. object). Keep the
     existing values’ intent.
   - Add only the fields `--strict` names as required or warns on (commonly `keywords`,
     `homepage`). Keep `name: "sdlc-agent-loop"` and bump nothing yet — the version bump is Task 03
     (locked pair with `agent-platform`).
   - Re-run after each change; stop when it exits `0`.

3. **Author the marketplace manifest** — `.claude-plugin/marketplace.json` in the agreed
   marketplace-repo layout (confirmed in step 5 of Before-you-start), listing one plugin:
   - `name: "sdlc-agent-loop"`, a `source` pointing at the plugin (a pinned git ref once Task 03
     tags a release; a relative path or branch ref is acceptable for now with a `TODO(task-03)` to
     pin it), `description` mirroring `plugin.json`.
   - Follow the marketplace schema the installed `claude plugin marketplace` command expects — run
     `claude plugin marketplace --help` if unsure of the field names.

4. **Verify locally against a checkout:**
   - `claude plugin marketplace add <local path to the marketplace manifest dir>`
   - `claude plugin install sdlc-agent-loop@<marketplace-name>`
   - `claude plugin validate --strict claude_plugin/` still exits `0`
   - `claude plugin marketplace remove <marketplace-name>` to leave the environment clean, and note
     in your close-out that install was verified.

5. **Do not** rewrite any SKILL.md or README prerequisite text here — that is Task 02. This task is
   the manifest and the marketplace entry only.

---

## Evaluation Criteria

- [ ] `claude plugin validate --strict claude_plugin/` exits `0` — command and output pasted
- [ ] `plugin.json` `license` is a valid SPDX proprietary expression; `name` is still `sdlc-agent-loop`; `version` unchanged
- [ ] `.claude-plugin/marketplace.json` exists, lists `sdlc-agent-loop`, and validates against the marketplace schema
- [ ] `claude plugin marketplace add <path>` succeeds
- [ ] `claude plugin install sdlc-agent-loop@<marketplace>` succeeds
- [ ] No public repo was created, no open-source license was set, monorepo visibility unchanged
- [ ] No file under `agent_core/`, `agent_monitoring/`, or `claude_plugin/skills/*/SKILL.md` was modified
- [ ] `uv run pytest` equals the pre-task baseline
