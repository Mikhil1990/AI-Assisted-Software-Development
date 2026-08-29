# Task 02: `agent-platform` Resolvable Without a Checkout

**Spec:** [Publish the Runtime Distribution](../spec-plan.md) — Implementation Plan steps 5–8
**Depends on:** Task 01 (the manifest is valid and the marketplace installs).
**Decisions:** all closed — [ADR 0052](../../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §2 (pinned Git ref, **not** PyPI), §3 (locked pair), VD3 (hosted login is a prerequisite), VD4 (documented + preflight check, no installer).

---

## ⚠️ Before you start — address these first

1. **Git ref, never PyPI.** No `build`, `twine`, `python -m build`, PyPI token, or Trusted
   Publishing workflow. The deliverable is that
   `pip install "agent-platform @ git+<url>@<ref>"` resolves — which it can *today* in principle,
   because `pyproject.toml` is a normal PEP 621 project at the repo root. The work is confirming it,
   pinning it, and rewriting the docs that still say `uv pip install -e .`.

2. **Metadata only in `pyproject.toml`.** You may add `[project.urls]` or wire a version string.
   You may not add or change a runtime dependency or touch anything under `agent_core/`. If it
   looks like you need to, stop — that is a seam (Review Note 7).

3. **The prerequisite list is bigger than one line.** Every place that says “install the repo” must
   become: Python ≥3.10 with `uv`, `codebase-memory-mcp` on `PATH`, `AGENT_PLATFORM_API_URL` +
   `AGENT_PLATFORM_PAT` set (minted from the hosted app’s Settings — VD3), the plugin installed from
   the marketplace, and a target repo onboarded with `agent-cli deploy`. Seven files carry that
   text — enumerate them before editing (grep `uv pip install -e` and `pip install -e`).

4. **The preflight check is minimal.** A single command that prints what is missing. Not a wizard,
   not auto-install, not a dependency on a new library.

5. **`uv run pytest`** after this task equals before — you are editing docs and packaging metadata.

---

## Steps

1. **Confirm off-machine resolution.** In a throwaway virtualenv with **no checkout of this repo**:
   ```
   python -m venv /tmp/r2 && /tmp/r2/bin/pip install "agent-platform @ git+<repo-url>@<branch-or-tag>"
   /tmp/r2/bin/agent-cli --help
   ```
   If it fails, capture why. Expected fixes are packaging-metadata only (e.g. a missing
   `[project.urls]`, a `MANIFEST.in` for non-`.py` data files the CLI needs at runtime, or the
   `packages` list in `[tool.setuptools]`). Record the exact install string that works.

2. **Pin the reference.** Use a tag placeholder (`@v<next>`) consistent with Task 03’s locked-pair
   tag, or a branch ref with a `TODO(task-03): pin to the release tag` note. Whatever Task 03 tags
   must be what the docs and `marketplace.json` point at.

3. **Rewrite the prerequisite text** in every file that currently says `uv pip install -e .` /
   `pip install -e .`:
   - `claude_plugin/README.md` § Prerequisites — the canonical list; make it complete (step 3 of
     Before-you-start).
   - `claude_plugin/skills/product-understanding/SKILL.md`,
     `claude_plugin/skills/incident-learning/SKILL.md`,
     `claude_plugin/skills/change-impact/SKILL.md`,
     `claude_plugin/skills/code-correction/SKILL.md`,
     `claude_plugin/skills/feature-planning/SKILL.md`,
     `claude_plugin/skills/feature-build/SKILL.md` — each has a prerequisite / setup mention; point
     it at the plugin README rather than duplicating the full list six times.
   - `cloud_deployment/README.md` — the GCP / AWS / Azure “known packaging gap” paragraphs: replace
     “until `agent-platform` … is published (or vendored)” with “install from the pinned Git ref
     `agent-platform @ git+…@<tag>` in the function’s `requirements.txt`”. This is the concrete
     close of unit R1’s stated cause — note it as such.
   - Re-grep afterwards to confirm no `-e .` prerequisite instruction remains (test/dev docs that
     use an editable install for *developing this repo* are fine and out of scope — only the
     *consumer* prerequisites change).

4. **Add the preflight check** — pick the lighter of:
   - a new `agent-cli doctor` subcommand in `agent_core/cli.py` (argument-parsing + checks only, no
     agent logic), or
   - `scripts/check_runtime_prereqs.py`.
   It checks and reports, one line each: `codebase-memory-mcp` resolvable on `PATH`;
   `AGENT_PLATFORM_API_URL` and `AGENT_PLATFORM_PAT` set; a `codebase-map.json` present in the
   target repo (onboarded). Exit non-zero if any check fails. Add a one-line pointer to it from
   `claude_plugin/README.md`.

5. **If a `doctor` subcommand was added**, update `map/05-surface-map.md` (the `agent-cli` command
   list). If only a `scripts/` file was added, no map change.

6. `uv run pytest` — confirm unchanged.

---

## Evaluation Criteria

- [ ] Fresh venv, no checkout: `pip install "agent-platform @ git+<url>@<ref>"` then `agent-cli --help` succeeds — exact install string recorded
- [ ] `pyproject.toml` changes are metadata only (no dependency added/removed, nothing under `agent_core/` touched)
- [ ] `grep -rn "pip install -e \." claude_plugin/ cloud_deployment/` returns nothing that is a *consumer* prerequisite instruction
- [ ] `claude_plugin/README.md` § Prerequisites lists: Python+`uv`, `codebase-memory-mcp`, `AGENT_PLATFORM_API_URL`/`_PAT`, marketplace plugin install, `agent-cli deploy` of the target repo
- [ ] The six SKILL.md files point at the README rather than carrying a stale `-e .` line
- [ ] `cloud_deployment/README.md` GCP/AWS/Azure sections name the pinned-ref install instead of the “not yet published” gap
- [ ] The preflight check reports each of the three missing-prerequisite cases distinctly and exits non-zero
- [ ] `map/05-surface-map.md` updated iff an `agent-cli doctor` subcommand was added
- [ ] `uv run pytest` equals the pre-task baseline
