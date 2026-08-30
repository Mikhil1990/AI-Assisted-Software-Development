# Task 03 — Clean-container end-to-end run + locked-pair release (closes R2 and R4)

**Spec:** [phase-b/18 — Onboarding is Job A Only](../spec-plan.md) · **Unit R4** · **Mode B** · **Stream:** `deployment`
**Depends on:** task 01 + task 02. **Blocks:** nothing — this closes unit R4 **and** unit R2's outstanding done-condition.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Review Notes 7, 8** and **§ Verified Decisions VD7**. Read
   [phase-b/16](../../16-publish-runtime-distribution/spec-plan.md) **§ Success Criteria**
   (the R2 criteria this run satisfies) and its `tasks/03` Steps 9–13 and the
   2026-08-30 impl-log entry (`phase-b-implementation-log.md`, "phase-b/16 … tasks/03 …
   v0.6.0 shipped") — that entry has the working container recipe and the
   `build/`-poisons-the-wheel gotcha.
2. **Read** [ADR 0052](../../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md)
   §3 (locked pair) and [ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
   (spool fallback).
3. **Record the test baseline:** `uv run pytest`. Should equal task 01's after-count
   (task 02 changed no logic). The only Python change in this task is the `__version__`
   string.
4. **Confirm the release starting point:** current `plugin.json` `version`, `pyproject.toml`
   `version`, `agent_core.__init__.__version__` — all `0.6.0` after R2. Confirm the latest
   tag is `v0.6.0` and the marketplace repo `source.ref` is `v0.6.0`. The new tag is the
   next patch/minor per the user's call — **ask which** if not already stated.
5. **K8:** the tag cut, the `git push`, and the marketplace-repo push each need explicit
   user approval, in-session, one at a time.
6. **Prerequisites you need from the user before the container run:**
   - a **throwaway public repo** URL with a scannable root (small; e.g. a trivial
     Python/JS repo). Confirm the `--scan-root`.
   - the container host can reach an `agent-cli serve` for the run ingest (as in R2), or
     accept the spool path as the verified outcome.

---

## Steps

### 1. Baseline + release-point confirmation

`uv run pytest`; `git tag --list 'v*'`; `grep version pyproject.toml claude_plugin/.claude-plugin/plugin.json agent_core/__init__.py`.
Record all of it.

### 2. Build the clean-container image

Reuse `scratchpad/Dockerfile.r2` (`python:3.12-slim-bookworm` + `uv` + `git` + Claude Code
native installer + the `codebase-memory-mcp` ELF binary; **no repo checkout, no editable
install**). Rebuild it fresh so it is not carrying a stale layer.

### 3. Version bump — the locked pair (one commit)

Bump together to the agreed version `<V>`:
- `claude_plugin/.claude-plugin/plugin.json` `version`
- `pyproject.toml` `[project] version`
- `agent_core/__init__.py` `__version__`

`claude plugin validate --strict claude_plugin/` → exit 0 at `<V>`. `uv run pytest` →
baseline. Commit (K8 — ask). **Do not tag yet** — verify first, tag the verified commit
(the R2 session had to force-move `v0.6.0` once because it tagged a poisoned tree).

### 4. Push the branch; cut the tag `v<V>` on the verified commit (K8, after step 6 passes)

Order: push branch → run the container against the pushed branch ref → if green, tag `v<V>`
→ push tag → update the marketplace repo.

### 5. Container run — the R2 + R4 done-condition

Inside the container (no checkout), against `git+…@<branch-or-tag>`:

```
claude plugin marketplace add https://github.com/Mikhil1990/sdlc-agent-loop-marketplace
claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace
pip install "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@<ref>"
agent-cli --help                                  # no 'deploy'
agent-cli doctor                                  # prereqs, with creds set → all OK
agent-cli onboard-repo --repo-url <throwaway public repo> --scan-root <root>
```

`onboard-repo` must exit 0 and emit the map summary JSON — this is the step `agent-cli
deploy` failed on in R2 (`scripts/` not in the wheel), now fixed by task 01's relocation.

### 6. One `change-impact` run reaching `GET /api/runs`

In the container, on a small diff against the onboarded repo, run the native change-impact
path (`/sdlc-agent-loop:change-impact` or the `agent-cli` helper the SKILL wraps). Confirm:
- the impact report is produced;
- the run reaches `GET /api/runs` with `initiated_by` populated (PAT, host `agent-cli
  serve`) — **or** is written to `~/.agent-platform/spool/runs.jsonl` (ADR 0044) if the
  backend is unreachable. Either is an acceptable pass; say which path was exercised.

### 7. Repoint the marketplace + SKILL refs to `v<V>` (K8)

- Marketplace repo `marketplace.json`: `plugins[0].version` `<V>`, `source.ref` `v<V>`,
  `source.sha` → the tagged commit sha. `claude plugin validate --strict` on it → 0. Push.
- Every SKILL.md / README `git+…@v0.6.0` → `@v<V>`. `grep -rn "@v0.6.0" claude_plugin/ *.md`
  → nothing.

### 8. Close-out — both units

- **Flip `phase-b/16` (R2) Status line**: `partial` → `built` · `<date>` · unit R2 · tests
  `<N>` · prose noting the R4 container run closed the done-condition, tag `v<V>`.
- **Flip `phase-b/18` (R4) Status line**: `decisions-closed` → `built` · `<date>` · unit R4
  · tests `<N>` · prose.
- **`docs/roadmap/unit-catalog.md`**:
  - R4 section — replace the "The decisions this needs (Mode A, ADR)" block with a
    one-line "decisions closed 2026-08-30, [ADR 0056]; built `<date>`" and collapse the
    prose (built units are one line — CLAUDE.md §2.4). Move R4 to the built-units history
    table.
  - R2 section — the "Done" condition currently says `agent-cli deploy`; repoint to
    `agent-cli onboard-repo`. Move R2 to the built-units history table.
  - The "Units with no existing spec" line lists **R4** — remove it (it has phase-b/18
    now). Add phase-b/18 → R4 to the § Spec mapping table.
- **`specs/README.md`**: row 16 (R2) status prose; add **row 18** for phase-b/18 (the
  rollup replaces the Status *column* but does not create rows — a missing row trips
  `spec_status_rollup.py --check`).
- **`docs/status/plugin-packaging.md`**: publish-path section — the deferred half is now
  done; `onboard-repo` is the onboarding command; note the projector relocation.
- **`docs/status/deployment.md`** + **`docs/status/phase-b-implementation-log.md`**: dated
  entries (impl-log per § 2.3.1 — every eval criterion with its command output, tests
  before/after, files touched, both Status flips).
- **`map/`**: apply any surface/module diffs not already done in task 02 (the projector
  module, the removed `deploy` surface). `map/05-surface-map.md` — add `agent-cli doctor`
  if not already there from R2; confirm no `deploy` row.
- Run `uv run python scripts/spec_status_rollup.py --check` — must exit 0.
- Refresh the bridge: `uv run agent-cli index-docs --repo-path .` (or let the Stop hook).

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` before first edit, in the log |
| 2 | Locked pair bumped together | `plugin.json` / `pyproject.toml` / `__version__` all `<V>`; `claude plugin validate --strict` exit 0 |
| 3 | Container has no checkout | `ls /work` empty; `test ! -e /work/AI-Assisted-Software-Development` |
| 4 | Marketplace add + install succeed | `✔ Successfully added marketplace` / `✔ Successfully installed`; `claude plugin list` → `Version: <V>`, enabled |
| 5 | Package installs from pinned ref | `pip install "agent-platform @ git+…@<ref>"` → `agent-platform==<V>`; `agent-cli --help` exit 0, **no `deploy`** |
| 6 | `onboard-repo` runs no-checkout | `agent-cli onboard-repo --repo-url <public repo>` exit 0, map summary JSON printed — **the criterion R2 could not meet** |
| 7 | `change-impact` run end-to-end | impact report produced in the container from the onboarded repo |
| 8 | Run reaches history | `GET /api/runs` (PAT) shows the run with `initiated_by` — or `~/.agent-platform/spool/runs.jsonl` has it (state which path) |
| 9 | One tag, all refs aligned | `git show v<V>:claude_plugin/.claude-plugin/plugin.json` → `<V>`; `pyproject` → `<V>`; SKILL refs `@v<V>`; `marketplace.json` `ref v<V>` + `sha` match |
| 10 | Both Status lines flipped | `phase-b/16` → `built`; `phase-b/18` → `built`; `spec_status_rollup.py --check` exit 0 |
| 11 | `unit-catalog.md` reconciled | R4 "decisions this needs" replaced with the closed reference; R2 "Done" says `onboard-repo`; both in the built-units table; spec-mapping has phase-b/18 |
| 12 | Ledgers + map updated | `deployment.md` + `phase-b-implementation-log.md` dated entries; `map/` has no `deploy` surface, has the projector module |
| 13 | Suite green | `uv run pytest` at or above baseline; `__version__`-only Python change |
