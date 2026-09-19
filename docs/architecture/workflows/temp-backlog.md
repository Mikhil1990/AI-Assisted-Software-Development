# Temporary backlog — work that the four test workflows need

Written 2026-09-19 from the decisions in [03-agent-test-workflows.md](03-agent-test-workflows.md).
**Temporary:** when an item is built, move its outcome to the owning spec/ledger and delete it from
here. This file is not a spec; each item below becomes one (Mode A first where it says so).

**How to read an item:** *Goal* (what the user wants) → *Today* (what the code does, with anchors) →
*Change* (what to build) → *Decisions to confirm* (defaults are marked **default**; the owner
confirms or overrides before Mode A closes) → *Done when* (checks a command or a screen can settle).

**Process rules that bind every item** (CLAUDE.md §1–§3, §9): docs → code → docs via `/tech-change`
or the spec lane; one migration per session at most; no tests added unless asked (K7); no commit
without being asked (K8); a seam or contract change needs an ADR (K1) and a `map/` row edit.

**Suggested order:** 2 (audit) → 3 (button) → 4 (incident store) → 1 (revert), because 1 touches the
most files and is safest last; 2–4 are independent of each other. Item 3 depends on nothing in 1.

---

## 1. Revert the cloud-change proposal gate — DevOps / Infrastructure become view-only

**Goal.** No agent proposes a cloud change and no `cloud_change` approval exists. The cloud agents
read and answer only. A suggested next step may appear as plain text in the answer, but nothing is
queued, approved or triggered. (Decided 2026-09-19.)

**Today.** Track C built the proposal path under specs phase-b/22–24 (ADR 0061, 0063) and gated it
with a `cloud_change` approval owned by the SRE/Ops slot. Anchors found in code:

| Layer | Where |
|---|---|
| Agent methods that build proposals | `agent_core/agents/devops.py` (`propose_rerun`, `author_pipeline`, both `kind="cloud_change"`); the Infrastructure agent's propose path |
| CLI commands | `agent-cli pipeline-rerun-proposal`, `pipeline-author` (`agent_core/cli/pipeline.py`); `infra-propose`, `infra-verify` (`agent_core/cli/infra.py`); parser text in `agent_core/cli/_main.py` |
| Proposal artifact | `agent_core/cloud_ops/proposal.py` (`ChangeProposal`, `kind: str = "cloud_change"`) |
| Hosted post | `agent_core/hosted_client.py` (posts a proposal → opens the approval) |
| Approval gate | `agent_monitoring/api/_helpers.py`: `CLOUD_CHANGE_GATE_TYPE`, `_require_cloud_change_approver`, `_approve_cloud_change_gate`, and the dispatch lines that route to them |
| Store | `reassign_pending_cloud_change_approvals` in `db.py`, `db_sqlite.py`, `db_postgres.py` |
| Packet admission | `agent_monitoring/packet_types.py` (`deployment_view` packet, `consumer="cloud_change"`); `agent_core/packet_admission.py` |
| SPA | the `cloud_change` card from spec phase-b/37 `tasks/02` |
| Plugin skill | `claude_plugin/skills/devops/SKILL.md` |
| Docs | `docs/product/hitl-decision-model.md` row 11, `approval-model.md`, `personas.md`, blocks `devops.md` / `infrastructure.md`, map files `01`–`05`; ADRs 0061/0063/0074/0094/0099/0101/0103/0108/0113/0114/0151 mention it |

**Change.**
1. **Mode A first.** This overrides ADR 0061 and 0063 and touches ADR 0103 §6 and 0151. Write one new
   ADR that supersedes the parts of them that create the gate (ADRs are append-only — supersede,
   never edit), and state what stays (read-only agents, `sre_ops` persona for release sign-off).
2. Remove the proposal commands, the `ChangeProposal` posting, the gate handlers and the SPA card.
3. Keep and re-word: `infra-audit`, `pipeline-audit`, `sre-digest` (read + answer). Their output may
   carry a text-only suggestion.
4. Update the hitl-decision-model, approval-model, personas, blocks and `map/` rows; regenerate the
   ADR index (`scripts/spec_status_rollup.py`).

**Decisions to confirm.**
- **Q1.1 — is `pipeline-author` (R9, drafts a new pipeline file as a draft PR, no deploy) in or out?**
  It reuses the `cloud_change` gate today. **Default: out** — it is a proposal, and you said only read.
  If kept, it needs a different (non-approval) home; that is a new decision.
- **Q1.2 — does `infra-propose`/`infra-verify` (Infrastructure agent) go too?** **Default: yes.**
- **Q1.3 — the `deployment_view` packet.** Infra/DevOps must today be admitted with a signed
  `deployment_view` packet before they may post a proposal (spec phase-d/22 `tasks/05`). With no
  proposal, do the read commands still require it? **Default: no — reads need no packet**; remove the
  packet type only if nothing else consumes it (check `packet_types.py` first).
- **Q1.4 — pending `cloud_change` approvals in production.** **Default:** a one-off, reviewed
  migration/script marks them `withdrawn`, and nothing is deleted. Check the count first with
  `agent-cli proddb` (read-only).
- **Q1.5 — the `sre_ops` persona slot.** **Default: keep** — release sign-off (ADR 0074) still uses it.

**Done when.** `grep -rn "cloud_change" agent_core agent_monitoring claude_plugin` returns 0 hits in
live code; `uv run pytest` passes (tests for removed paths are deleted only with the owner's OK);
`claude plugin validate --strict` passes; the docs above have no live mention; the ADR exists and
0061/0063 show as superseded in the generated index.

**Size.** Large. Split into two sessions: (a) remove code + store + SPA; (b) docs, ADR, map, prod data.
No migration is required unless Q1.4 needs one.

---

## 2. Whole-repo audit — critical gaps only, from what the product is

> **✅ Mode A closed 2026-09-19** — spec [phase-b/46](../../constitution/specs/phase-b/46-whole-repo-audit-critical-promises/spec-plan.md)
> (decisions closed; two sessions, tasks 01 → 02, no migration) and
> [ADR 0171](../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md).
> One narrowing the owner decided in the session: **exposure risks are out of v1** — "critical" is
> documented promises the code does not keep only; exposure checks need their own unit and ADR.
> The brief below is kept as written for the record.

**Goal.** One run reads the repo's tech stack, works out what the product is and how its workflow
runs, and reports only the **critical** gaps in a readable report. A human reads it and raises work
requests by hand (Workflow C, no automation). (Owner's original idea, 2026-09-19.)

**Today.** `agent-cli audit` (`agent_core/cli/audit.py::cmd_audit`) runs
`agent_core/audit.py::run_deterministic_pass` then an LLM narration (`agent_core/agents/audit.py`).
**It checks exactly one thing:** files whose dependency-graph degree is ≥ 8 ("keystone
concentration", Verified Decision 1 of phase-4/01), capped at 20. That is not a whole-repo audit.
- The report is stored in `audit_reports` (migration `0013`, both backends) with a delta against the
  previous report of the same `kind`. **No API route or SPA screen reads it**, and no plugin skill exists.
- It needs `codebase-map.json` under `--repo-path`, default `"."`. Hosted, that is our own `/app`
  image, not the customer's clone — **doc 01 row 4.8 is this exact defect**; no enqueue site fires it.
- Cost is bounded by construction (`MAX_CANDIDATES`); widening it is a cost decision (ADR 0006).

**Base = the product brain (Product Understanding output).** Inputs the audit may read, all already
stored per product: the baseline sections (built: 01 goals, 03 scope, 05 blocks, 10 quality,
11 risks, 12 glossary — `BASELINE_SECTIONS`; **02, 04, 06, 07, 08, 09 have no drafting agent**), the
product profile answers (stack, cloud, observability, ticketing), the mirrored repo docs, and the
code map (files, edges, endpoints, entities).

**Change.**
1. **Mode A first** — a spec and one ADR that fix the shape below.
2. Code picks the candidates deterministically (the LLM never invents one): stack and entry points
   from the map and profile; workflow from the endpoints/entities; and for each, evidence of a gap,
   e.g. a keystone file no block names, a section-11 risk with no incident or test behind it, a
   documented block with no code, an endpoint no doc mentions, a stale or "I don't know" section.
3. The LLM only **ranks and explains** the capped candidate set. **A finding must cite its evidence
   (a section, file or endpoint); code drops any finding without one.**
4. **Critical only:** hard cap (default 10), ranked, each with a one-line "why it is critical". The
   report opens with a **limits line** naming which brain sections were empty, so a thin brain is
   never hidden.
5. Route the audit through `per_run_checkout` (`agent_core/cli/_clone.py`) — the row-4.8 fix for this
   command. Persist to `audit_reports`; add an app route to read it, a report screen (Home "what was
   found", ADR 0163) and a markdown download.

**Risks to design against** (from the 2026-09-19 review): invented gaps (evidence rule, item 3);
reports too long (cap, item 4); a thin brain (limits line); reports that change run to run
(deterministic candidates, item 2; same candidates → same fingerprint); cost on a large repo
(candidate cap).

**Decisions to confirm.**
- **Q2.1 — "critical" definition. Decided 2026-09-19:** two kinds only. (1) **A documented promise the
  code does not keep** — the biggest one, because the work is spec-driven: ADRs, specs, the baseline
  sections and `product-rules.md` say what must be true, and the audit checks the code against them.
  (2) **An exposure risk** visible in the code or profile. Everything else (untested files, undocumented
  files, stale sections) is out of v1. The candidate builder therefore starts from the ADRs/specs/
  rules, pulls out checkable promises (a route, a table, a guard, a "never"/"always" rule) and asks the
  code map whether the code has them.
- **Q2.2 — empty sections.** **Default:** name them in the limits line; not findings.
- **Q2.3 — who runs it.** **Default:** admin presses "Run audit" on the Product page.
- **Q2.4 — cap.** **Default: 10 findings**, candidate set ≤ 20.

**Done when.** On a connected test repo: a run yields a report of ≤ 10 findings, each with an evidence
citation that resolves to a real file/section; a finding with no evidence never appears (checked by
feeding a candidate with none); the limits line lists the empty sections; the report reads the
customer clone (change a file in the clone, re-run, see the report change); a second run shows a
delta; `audit_reports` has 2 rows; no path touches `/app`.

**Size.** Medium-large: (a) Mode A (spec + ADR); (b) candidate builder + evidence rule + per-run
clone; (c) route + screen. No migration expected (table exists); confirm at spec time.

---

## 3. "How it is deployed" write-up (§07) and the "Check deployment" button

> **✅ Mode A closed 2026-09-19** — spec [phase-b/47](../../constitution/specs/phase-b/47-deployment-write-up-and-check-button/spec-plan.md)
> (decisions closed; two sessions, tasks 01 → 02, one data-only migration — ontology v4 — in tasks 01) and
> [ADR 0172](../../decisions/0172-baseline-section-07-is-a-cloud-read-human-confirmed-write-up-rendered-by-code-and-deployment-checking-is-view-only.md).
> Widened in the session (owner): the write-up also captures cloud pieces (API gateways, secret
> vaults, log capture, per connected cloud), **read from the cloud and confirmed**, never typed by
> hand; the button answers the pipeline run for the commit only. The brief below is kept as written
> for the record.

**Goal.** The owner fills in, once per product, how the product is deployed — a list of pipelines
with guided questions — and every deployment check reads that write-up. After a code commit, the
Activity page shows a **Check deployment** button that reads the cloud and shows whether the
pipeline ran and passed. View only; nothing is triggered. (Decided 2026-09-19.)

**Today.**
- **The home for it exists:** baseline section **07 "How it is deployed"** (`ARC42_SECTION_LABEL` in
  `agent_monitoring/frontend/src/copy.ts`; owner persona `sre_ops`, `sectionOwnership.ts`, `_helpers.py`
  section→persona map). It has **no drafting agent** and no derivation in `BASELINE_SECTIONS`; a human
  can author a section through `POST /api/baseline/sections` (stamps `authored:<email>`, ADR 0076 §1);
  it is product-scoped, versioned by content hash, ratified by a human and can go stale (ADR 0047, 0035).
- **Precedent for a structured source rendered into a section:** §05 is the roster rendered into
  prose by code (`derive_section_05_from_roster`, ADR 0092 §4).
- **The Product-tab questions do not cover deployment.** Ontology **v3** (`CURRENT_ONTOLOGY_VERSION = 3`)
  has `cloud_and_deployment` (cloud provider, repo access, secret binding, GitHub installation id, ADO
  org/project) but **no** pipeline, trigger or environment question. The `cicd_pipelines` group with
  `pipeline_config_path` / `deploy_trigger` existed only in v2. *(An earlier note in this file said
  they were current; that was wrong.)*
- **The read exists:** `agent-cli pipeline-audit --system github|azure|aws`
  (`agent_core/cli/pipeline.py::cmd_pipeline_audit`) lists pipelines and recent runs
  (`agent_core/integrations/pipeline_query*.py`, GET/list only; each run carries status, conclusion,
  start time, **head commit SHA** and a URL) using the R12 cloud grant. `infra-audit` reads what is
  running in the cloud. **Nothing in the app starts either.** Jobs are enqueued by `db.create_job(...)`
  in helpers such as `enqueue_reindex_job`; the HTTP allow-list `ALLOWED_HTTP_JOB_ACTIONS` is
  `{impact-pr, reindex-push, plan}`.
- The Activity page (`frontend/src/pages/Activity.tsx`) lists runs and jobs (`WorkRow`).

**Change.**
1. **Mode A first** — one ADR: §07 gets a structured source (ontology v4) rendered deterministically
   into §07 prose, with SRE/Ops ratifying it, like §05.
2. **Ontology v4, group `deployment`, one entry per pipeline** (whether the ontology can repeat a
   group, as `parts` does, is the first thing Mode A checks in `loader.py`). Per pipeline: system
   (GitHub / Azure DevOps / AWS); pipeline name or id; trigger (merge to main / tag / manual /
   schedule); branch; environments and their order; typical run time; where the result is seen; who
   to ask when it fails. Each answer keeps the existing "I don't know" option and answer states.
3. A code renderer writes the §07 draft from the answers (no LLM), so a change of answer updates the
   section and the SRE/Ops signature goes stale as it should.
4. Placement: the **connectors area** — a "How it is deployed" panel next to the cloud access panel
   — with a summary on the Product tab. Confirm the exact panel at spec time (ADR 0165 keeps cloud in
   Settings).
5. **Check deployment button on the Activity page**, on the row of a succeeded Feature Build run that
   opened a PR — the **code commit is the trigger that shows the button** (decided 2026-09-19). The
   platform does **not** detect the merge; pressing the button only after the PR is approved and merged
   is the human's responsibility. Shown only when §07 lists a pipeline whose trigger is merge to
   main/tag. Press → hosted job `pipeline-status` → finds the run for that commit (`head_sha`; fallback:
   newest run on the pipeline's branch) → shows passed / failed / still running / no run found, with a
   link. Pressed before the merge it simply says no run found yet. **Nothing is posted, approved or
   re-run.**
6. Item 1 removes the re-run proposal; this button must not depend on it.

**Decisions to confirm.**
- **Q3.1 — the "commit" event. Decided 2026-09-19:** a succeeded Feature Build run that opened a PR;
  the human presses only after PR approval. A change made outside the platform has no run row, so it
  gets no button — accepted.
- **Q3.2 — repeat groups. Decided 2026-09-19:** one per-product list of pipelines. **Checked:** the
  ontology already has a `record_list` field type (used by "parts": a list of items, each with its own
  small set of questions; items cannot nest). Pipelines become one `record_list` field, so no new
  capability is needed; per-item fields must be flat (environments is a plain list of names).
- **Q3.3 — who fills the write-up and who presses the button.** **Default:** fill = admin or SRE/Ops
  (the §07 owner, ADR 0151); press = any org member on a dossier they can see (it only reads).
- **Q3.4 — migrations.** **Default: none** if answers live in the existing profile-answer store; the
  ontology version bump is a file change. Confirm at spec time; if a table is needed, that is the
  session's one migration.
- **Q3.5 — first real use of R12.** This is the first hosted job that uses customer-cloud read
  credentials on a user action; the test must record honestly what could not be verified.

**Done when.** A test product has a §07 with two pipelines (one merge-triggered, one manual); the
rendered §07 matches the answers word for word on the fields; changing an answer bumps §07 and stales
the signature; on the Activity page the button appears only on the succeeded build-with-PR row and
only for the merge-triggered pipeline; after a real merge the card shows the correct run for that
commit, and pressing again after it finishes shows the final result; a cloud-side check shows the
platform created and re-ran nothing.

**Size.** Two sessions: (a) Mode A + ontology v4 + renderer + the write-up panel; (b) the
`pipeline-status` job, the route and the Activity button. One session each; no combining.

---

## 4. Incident log written to a server-maintained table

> **✅ Mode A closed 2026-09-19, widened in the session** — spec
> [phase-b/48](../../constitution/specs/phase-b/48-incidents-versus-known-noise/spec-plan.md)
> (decisions closed; two grouped sessions, one migration — two tables, `incident_records` +
> `signal_records`) and [ADR 0174](../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md).
> The widening (owner): what is worth showing at all — per-product signature store, never-seen-only
> candidates, a collapsed count line for known noise, an LLM-drafted log profile, and raw-log window
> reads for all three clouds via the developer's own sign-in. The brief below is kept as written for
> the record; ADR 0174 §10 carries the table's final columns.

**Goal.** When Workflow D solves a bug, the incident is written down once, in a place **our server
keeps**, and every agent that needs past incidents reads it from there. (Decided 2026-09-19.)

**Today.** Incidents live only as `incidents/*.md` in the **customer's own repo**:
- Incident Learning reads `<repo>/incidents/*.md` (frontmatter `title`, `date`, `severity`, `files`,
  …; `docs/architecture/blocks/incident-learning.md`), and correlates via git history and one-hop
  graph adjacency (ADR 0125).
- Hosted, the D7 doc mirror copies the repo's docs byte-for-byte into `doc_mirror_files`
  (`agent_monitoring/doc_mirror.py`, ADR 0075 — "verbatim" is a rule there); baseline §11 is derived
  from the mirrored `incidents/**` (`product_import._connection_incident_files`, ADR 0136), and
  `doc_corpus.py` deliberately excludes `incidents/**` from the product-description corpus.
- Other readers: `agent_core/sre_digest.py` (`<repo>/incidents/`), `cli/plan_build.py` (two places),
  the postmortem enrichment of unit A8 (ADR 0124).
- **Nothing writes an incident.** Writing the file is manual (Workflow D step D4). Our servers never
  write to a customer repo (ADR 0149), and the mirror is a read-only copy, so neither can be the home.
- The wiki (`agent_monitoring/wiki.py`) is a how-to store with compiled/authored pages, not an
  incident log; putting incidents there would blur ADR 0112's boundaries.

**Change (default design).**
1. **Mode A first** — ADR: a server-owned incident store is a second source beside the repo mirror.
2. A small table `incident_records` (tenant-scoped, both DB backends, one migration): id, product/
   connection, title, date, severity, files, summary, root cause, fix reference (PR/commit),
   `source` (`app` | `mirror`), created_by, created_at. Body kept as markdown in the **same
   frontmatter shape** the current parser already reads, so existing code can reuse it.
3. A route + form to create one: prefilled from the dossier (kind `incident`/`bug`) and, if wanted, the
   `logdigest` output, so the human confirms rather than types.
4. One loader that returns mirror rows **plus** app rows to every reader listed above (single function,
   not five copies). Mirror rows stay verbatim and untouched.
5. Dedupe rule when the same incident exists in both places (by title+date or a stored key).

**Decisions to confirm.**
- **Q4.1 — home. Decided 2026-09-19: new table `incident_records`; it is a plain log.** Alternatives: extend `doc_mirror_files`
  with a server-authored flag (breaks its "verbatim" rule); wiki page (wrong purpose).
- **Q4.2 — who writes it, and when?** **Default:** a person with a dossier-owner role presses "Record
  incident" on a closed `bug`/`incident` dossier; never automatic (no loops).
- **Q4.3 — does it also get exported back to the repo?** **Default: no** in v1 — export would be a
  file the developer's Claude Code commits; decide later.
- **Q4.4 — does adding an incident redraft §11 and re-stale signatures?** §11 reads the incident
  corpus (ADR 0136 digest). **Default:** yes it moves the digest, exactly as a new mirrored postmortem
  does today; confirm this is acceptable, or gate it behind the next onboard.
- **Q4.5 — one migration.** Yes, this is the session's one; keep the SPA/loader work in a second.

**Done when.** Record an incident in the app; `incident-learning` (hosted and local paths) cites it on
a diff touching the same files; `sre-digest` and §11 include it; a mirrored incident and an app
incident for the same file both appear once each; the mirror rows are byte-identical before/after;
`uv run pytest` passes on both DB backends.

**Size.** Medium-large: (a) Mode A + ADR + migration + store on both backends; (b) loader for all
readers; (c) route + form. Do not combine (a) and (c).

---

## Cross-item notes

- **Test baseline** before any code session: `uv sync --extra dev --extra monitoring && uv run pytest`
  (CLAUDE.md §8 states `691 passed`; record the real number first).
- **Before any workflow test:** the setup in [03-agent-test-workflows.md](03-agent-test-workflows.md) §6
  (PAT, `agent-cli doctor`, repo onboarded, agents switched on).
- **Plugin release** is unrelated to these items but blocks a clean new-user install: `plugin.json` is
  0.6.13 while the marketplace pins tag v0.6.11 and `pyproject.toml` says 0.6.1
  (see `docs/status/plugin-packaging.md`).
- **Workflow test order stays A → B → D → C.** Until item 2, C1 runs the old one-category audit;
  until item 3, A8 is a manual pipeline check; until item 4, D4 is a hand-written file in the repo.
