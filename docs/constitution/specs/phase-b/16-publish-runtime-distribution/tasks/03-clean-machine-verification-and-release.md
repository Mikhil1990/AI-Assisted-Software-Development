# Task 03: Clean-Machine Verification & Release

**Spec:** [Publish the Runtime Distribution](../spec-plan.md) — Implementation Plan steps 9–13
**Depends on:** Task 01 (valid manifest + marketplace) **and** Task 02 (package resolvable from a Git ref, docs rewritten).
**Decisions:** all closed — [ADR 0052](../../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) §3 (one paired tag), VD5 (clean-container end-to-end run is the verification), VD3 (hosted login prerequisite).

---

## ⚠️ Before you start — address these first

1. **This task is where the unit’s done-condition is actually met** — “installs and runs from its
   published source on a machine with no local checkout”. Everything before was setup. If you cannot
   get a clean environment (container or fresh VM), **say so and stop** — do not report the
   done-condition met from a machine that has the repo checked out or an editable install. That is
   the exact self-report `05-verification` forbids.

2. **The clean environment needs the org-scoped git credential** (deploy key or token) that grants
   both marketplace access and `pip install git+…` resolution. Provision it the same way a real
   connected org would. A credential-less failure is a documentation bug in Task 02’s prerequisite
   list — fix it there; it is **not** a reason to fall back to PyPI.

3. **You need a throwaway *public* target repo** for `agent-cli deploy` (a tiny one — a few Python
   files with a diff to analyse). The connected-org git credential is for *our* distribution, not
   for the customer’s code; keep them separate.

4. **The hosted backend** (`AGENT_PLATFORM_API_URL` → `app.vyomgrid.com` or a local
   `agent-cli serve`) and a valid `AGENT_PLATFORM_PAT` must be reachable for the “run reaches
   `GET /api/runs`” criterion. If you deliberately test the offline path instead, verify the spool
   file and say which path you verified.

5. **The release is one git tag.** `plugin.json` `version` and the `agent-platform` version pinned
   by the SKILL prerequisites + `marketplace.json` must all be that tag. Do not tag until the
   clean-machine run passes. **Do not push the tag without asking the user** (K8).

---

## Steps

1. **Stand up the clean environment** — a container image with: Python ≥3.10 + `uv`, the
   `codebase-memory-mcp` binary, Claude Code, `git`, and the org-scoped git credential configured.
   No checkout of this repo, no editable install. Record the image definition in the close-out
   notes (it is the reproducible artefact, even though it is not shipped as a product — VD4).

2. **Install the distribution, in order:**
   - `claude plugin marketplace add <private marketplace repo/url>`
   - `claude plugin install sdlc-agent-loop@<marketplace>`
   - `pip install "agent-platform @ git+<url>@<candidate-tag>"`
   - `agent-cli --help` and `agent-cli doctor` (or `scripts/check_runtime_prereqs.py`) — `doctor`
     should now pass every check.

3. **Onboard a target repo:** `agent-cli deploy --repo-url <throwaway public repo>`. Confirm it
   produces `codebase-map.json` and `constitution/product/product-rules.md`.

4. **Run one skill end to end:** invoke `/sdlc-agent-loop:change-impact` (or the native path the
   SKILL.md documents) against a diff in the target repo. Confirm the impact report is produced.

5. **Confirm the run is recorded:** `GET /api/runs` (with the PAT) shows the run with `initiated_by`
   populated. If the backend was intentionally unreachable, confirm the record is in
   `~/.agent-platform/spool/runs.jsonl` instead and note which path you verified
   ([ADR 0044](../../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)).

6. **Cut the paired release:**
   - Set `claude_plugin/.claude-plugin/plugin.json` `version` to the release version.
   - Confirm the `agent-platform` version identifier (`pyproject.toml` / version string) matches.
   - Tag: `v<version>`. Point `marketplace.json` `source` and every SKILL/README `git+…@<ref>` at
     the tag (remove the `TODO(task-03)` markers from Task 01/02).
   - **Ask the user before pushing the tag or the marketplace repo** (K8).

7. **Update `docs/status/plugin-packaging.md`:** replace the “Publish path (once the wedge works
   end-to-end)” paragraph — which currently says “push to a public GitHub repo … or submit to the
   `claude-community` marketplace” — with the private marketplace + pinned-ref install path per
   [ADR 0052](../../../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md).

8. **Close the loop:**
   - `docs/status/phase-b-implementation-log.md` — dated entry (§2.3.1 shape: which steps, which
     criteria verified and by what signal, which not and why, pytest before/after, files touched,
     where the next session starts).
   - `docs/status/deployment.md` — dated entry.
   - Flip this spec’s **Status** line to `built` with the date, tag, and what was stub-verified only.
   - `specs/README.md` row 16; `unit-catalog.md` R2 status (`### Unit build status` is generated —
     edit the R2 prose section, not the table).
   - `map/03-runtime-flows.md` if the install/onboard flow is tracked there; `map/05-surface-map.md`
     if `agent-cli doctor` was added in Task 02 and not yet recorded.

---

## Evaluation Criteria

- [ ] The verification ran on an environment with **no checkout of this repo and no editable install** — stated explicitly, with the image/VM definition recorded
- [ ] `claude plugin marketplace add` + `claude plugin install sdlc-agent-loop@<marketplace>` succeed on that environment
- [ ] `pip install "agent-platform @ git+<url>@<tag>"` succeeds there; `agent-cli --help` and the preflight check pass
- [ ] `agent-cli deploy --repo-url <throwaway public repo>` produces `codebase-map.json` + `product-rules.md`
- [ ] One `change-impact` run produces its impact report
- [ ] The run appears in `GET /api/runs` with `initiated_by` populated — or (offline path) in `~/.agent-platform/spool/runs.jsonl`; which path was verified is stated
- [ ] `claude plugin validate --strict claude_plugin/` still exits `0` at the release version
- [ ] One git tag `v<version>`; `plugin.json` `version`, the `agent-platform` version, `marketplace.json` `source`, and the SKILL/README `git+…@` refs all point at it
- [ ] Tag / marketplace-repo push was done only after explicit user approval (K8)
- [ ] `docs/status/plugin-packaging.md` publish-path section rewritten; no “public GitHub repo” / “claude-community” instruction remains as the current plan
- [ ] `phase-b-implementation-log.md` + `deployment.md` dated entries; Status line flipped; `specs/README.md`, `unit-catalog.md` updated
- [ ] `uv run pytest` at or above baseline
