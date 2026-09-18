# Brief — the product brain reads almost none of the documentation it stores

**Run this as `/tech-change` (docs → code → docs), plan-then-execute. Not a spec Mode A/B session.**
**Stream: `agent-context`.** One dated diary entry in `docs/status/agent-context.md` at close.

---

## 0. Why this exists — real evidence, not a hypothesis

On 2026-09-17 the author onboarded `Mikhil1990/personalAgent` into production (org **PocketGrid**,
`21fb7204-78dc-4a5f-bee7-bcc75bfee683`, connection `e5f6cc06-24e2-4c6e-8d6b-10de05d89f8d`) and ran
`understand-product` eight times. The prod DB was read directly. What it holds:

| Table | Rows | |
|---|---|---|
| `doc_mirror_files` | **6** | `CLAUDE.md`, `docs/00-product-brief.md`, `docs/01-seed-app.md`, `docs/02-feature-roadmap.md`, `docs/03-dogfood-log.md`, `docs/seed-session-prompt.md` — **54,803 chars total** |
| `baseline_sections` | 3 | `01` (1,848 chars), `03` (1,934), `12` (415) — all `v6`, all **`ratified`** |
| `product_blocks` / `product_seams` / `block_realizations` / `seam_consumers` | **0 / 0 / 0 / 0** | |
| `product_profile_answers` | 13 | incl. `parts` with 3 entries (backend `""`, frontend `android`, +1) |
| `product_questions` | 8 | |

`onboarding_state` for that connection: `files: 46, edges: 107, endpoints: 0, entities: 57`,
`folders: 11` (`android`, `backend`, `deploy`, `docs`, `android/app`, `backend/app`, …),
`mirror_docs: {stored: 6}`, `docs_bridge: {docs_indexed: 5, sections_indexed: 71}`.

**Derived §01 says, verbatim:**

> *"The repository has no README, so the description above reflects the owner's stated profile of the
> product; no additional documentation was available at the time this baseline was drafted."*

That is false. 54,803 characters of the owner's own product documentation were mirrored by the same
onboarding run, including a 7,736-char product brief that opens by stating exactly what the product
is, who it is for, its pipeline and its stack.

**The interview then asked the user questions its own mirror already answered:**

- *"The repository has no README, so we can't tell from the code alone: what does personalAgent do,
  and who is it for?"* — `docs/00-product-brief.md` §1–§3 answers this in full.
- *"What is the main programming language?"* evidence: *"no dependency manifests or file listings
  were captured"* — the repo has 20 `.kt`, 13 `.py`, `backend/pyproject.toml`,
  `android/gradle/libs.versions.toml`, 3 `.gradle.kts`, and the map had 46 files. The user answered
  **None → `__unknown__`**, so §01 describes the product with no stack at all.
- *"Which cloud provider hosts this product?"* evidence: *"No infrastructure-as-code files… no README
  hosting details"* — `deploy/f14-cloud-run.sh` exists and the brief says GCP Cloud Run.

**Proof the fix is possible, from the same run:** the `draft_repo_profile` pass *did* read the
mirror — its output cites `docs/seed-session-prompt.md` and `CLAUDE.md` by name with real content.
One pass reads the mirrored docs; the baseline deriver and the question generator do not.

---

## 1. Root cause — one filter

`agent_core/agents/product_import.py:437-451`:

```python
_README_PREFIX = "readme"

def _connection_readme_files(conn, org_id, repo_connection_id):
    for row in monitoring_db.get_doc_mirror_files(conn, org_id, repo_connection_id):
        path = row.get("file_path") or ""
        if "/" in path or not path.lower().startswith(_README_PREFIX):
            continue
```

This is what fills `repositories[].readme_files` in
`agent_core/baseline_deriver.py::_product_input_document` (line ~198) — the entire documentary input
to sections 01/03/12.

**The asymmetry to close.** `agent_core/agents/onboarding.py::discover_doc_mirror_files` (line 74)
collects broadly and deliberately — `docs_bridge.DEFAULT_DOC_ROOTS` = `("constitution", "incidents",
"docs")` recursively minus `EXCLUDED_DOC_DIRS = ("archive",)`, **plus** top-level
`README*`/`CONTRIBUTING*`/`CHANGELOG*`/`AGENTS*`/`CLAUDE*`. The reader then throws away everything
except top-level `readme*`. `CLAUDE.md` is dropped (top-level, wrong name); every `docs/*.md` is
dropped (contains `/`).

---

## 2. The logic to build — decided, do not re-open

The owner decided this in the investigating session. **Deterministic selection under a character
budget. No LLM triage pass.** An LLM triage call was considered and rejected: it costs a call, it can
truncate (ADR 0122), and a non-deterministic selection changes `input_digest` on every run, which is
the redraft loop ADR 0135 already fixed once.

Scale the rule has to survive, both real:

- `personalAgent`: 6 docs, 54,803 chars → **under budget, everything is read**, no selection needed.
- This repo: **744 tracked `.md` files, 9.9 MB** → far over budget, must order and cut.

### 2.1 The rule

1. Start from **every** `doc_mirror_files` row for the connection — not a filtered subset.
2. If the total character count is **at or under the budget, include them all** and stop. No ordering
   work, no cut.
3. Otherwise order deterministically and add whole files until the next file would exceed the budget:
   - **Tier 1** — top-level files: `README*`, then `AGENTS*`, `CLAUDE*`, `CONTRIBUTING*`, `CHANGELOG*`.
   - **Tier 2** — `docs/**`, shallowest path depth first.
   - **Tier 3** — everything else (`constitution/**`, and any other mirrored root).
   - Inside every tier, sort by path, ascending, as the tiebreak.
4. **Cut whole files, never mid-file.** A truncated document reads to the model as a complete one and
   is worse than an absent one.
5. **Skipping is not silent.** The input document records which files were included and how many were
   left out; the derived section must be able to say what it was allowed to see.

### 2.2 Constraints that bind the implementation

- **Digest stability (ADR 0135 / ADR 0143).** Same repository state must produce the same input
  document, byte for byte. Keep `_repo_identity`'s `(remote_url, scan_root)` key and the existing
  stable-sort discipline. A selection that varies run to run is a defect, not a nuance.
- **The empty case stays explicit** (Review Note 3, already honoured): a connection with no
  qualifying docs is a named entry with an empty list, **never** an omitted entry — an omission reads
  to the model as "this repository does not exist".
- **`_connection_incident_files` stays separate** and keeps its `incidents/` prefix. Its docstring
  states why: the two digests must move independently, so a changed README does not redraft §11 and a
  new postmortem does not redraft 01/03/12. **Do not merge the two loaders into one parameterized
  helper.** If the new selection helper is shared, the two call sites must still produce independent
  digests.
- Widening what feeds the baseline is a change to decided behaviour (ADR 0075 mirror scope, ADR 0135
  input shape). **Record an ADR** — append-only, next free number in `docs/decisions/`.
- The budget is a named constant with a stated rationale, not a magic number, and not a config knob
  nobody will turn. ~55k chars fits whole; pick the cap against the agents' real token budgets and say
  in the ADR why that number.

### 2.3 Feed the same corpus to the question generator

Three of the eight questions asked the user for facts the mirror already held, each citing "no
evidence was captured" as its reason. Whatever selection the deriver gets, the interview's evidence
gathering gets the same one. Ask before widening scope here if it turns out to be a separate seam —
but do not ship the deriver fix and leave the interview blind.

---

## 3. The other gaps found, ranked — decide in plan, then do

**G1 — the parts tree never becomes structure.** The user's tree selection is stored as
`product_profile_answers.parts` (3 entries) and reaches §03 as prose (*"two identified parts"*), but
`product_blocks`/`product_seams`/`block_realizations`/`seam_consumers` are all `0`. Those rows are
written by `import_repo_proposal` (`agent_core/agents/product_import.py:138`), which runs under
`import-product`. `understand-product` derives only `("01","03","12")`
(`agent_core/cli/onboard.py:701`; `PRODUCT_DESCRIPTION_SECTIONS`, `product_import.py:703`), and §05 is
derived elsewhere (`product_import.py:663`) from a roster that is empty. Net effect: onboarding a repo
through the Product tab produces **no machine-readable model of the product at all**.
`onboarding_state.folders` (11 folders, already captured) plus the `parts` answer are enough to fill
blocks and realizations with **no LLM call**. Decide in plan whether this lands here or is its own
unit — but say which, and say it to the user.

**G2 — API surface invisible.** `endpoints: 0` for a repo with four real FastAPI routes
(`GET /health`, `POST /v1/events`, `GET /v1/events`, `POST /v1/ask` in `backend/app/main.py`). This
repo's own map finds 228 endpoints, so detection works in general. **Unverified hypothesis:**
personalAgent declares routes inside a `create_app()` factory, ours at module level. Verify against
the real graph before changing anything; if confirmed it is a `codebase-memory-mcp` coverage gap, not
ours — say so rather than patching around it.

**G3 — Kotlin is not code.** `CODE_SUFFIXES` in `agent_core/context/codebase_map_project.py:62` is
`{.py .ts .tsx .js .jsx .go .rs .java .cs}`. No `.kt`, so 20 of 46 files — the product's entire
user-facing half — are typed `kind: "file"`. Check what actually consumes `kind` before assuming the
fix is free.

**G4 — `scan_root` is a cosmetic value presented as a fact.** It defaults to `"src"`
(`agent_monitoring/api/_helpers.py:2860`, `agent_core/cli/_main.py:60`), was `"src"` for a repo with no
`src/` directory, and filters nothing: `codebase_map_project.py:283` writes it into the map's `root`
label, and `agent_core/agents/onboarding.py:368` states outright *"`scan_root` does not scope
indexing"*. `Product.tsx:1033` confirms the parts tree never reaches it either. Derived §03 then
surfaced it to the reader as *"(note the scan root `src`)"*. At minimum stop leaking it into derived
prose. Whether the column should exist at all is a bigger question — raise it, do not decide it alone.

**G5 — a hallucinated identifier in ratified text.** §03 contains
`https://github.com/Mikhel1990/personalAgent` — **"Mikhel"**, not "Mikhil". §01 has it right. The
remote URL is a stored fact passed straight into the input document; a model retyping it instead of
copying it is the bug. Consider whether identifiers should be non-generated.

**G6 — nothing checks whether a baseline is worth signing.** All three sections are `ratified` while
their own text says three times *"requires a human check"*, *"cannot be evidenced"*, *"no quality
requirements can be inferred"* — and §12 is 415 chars of glossary restating one profile sentence.
**This is a product decision, not a code fix.** Do not build a gate in this session. Write it up for
the user and let them decide; it may belong in `docs/status/backlog.md`.

---

## 4. Scope

**In:** §2 (the selection rule + ADR), §2.3 (same corpus to the interview), and whichever of G1–G5 the
plan justifies.

**Out:** G6 (needs a product decision). Any change to `understand-product`'s section list. Any new
stored artifact hosted-side (ADR 0015) without its own ADR. Re-running production onboarding.

---

## 5. Verification — external signal only, no self-report

1. `uv sync --extra dev --extra monitoring && uv run pytest` — **record the count before the first
   edit** and after. The last recorded baseline is `673 passed`; if yours differs, say so up front
   rather than absorbing it.
2. **Prove the selection on both real repos**, not on a fixture: 6 files / 54,803 chars must come
   through whole; 744 files / 9.9 MB must cut at the budget on a whole-file boundary, in the tier
   order above.
3. **Prove the digest is stable** — assemble the input document twice from the same stored state and
   compare `input_digest`. Equal, or the change is wrong.
4. **Prove the digests stay independent** — a changed mirrored doc must not move §11's digest, and a
   new `incidents/` file must not move 01/03/12's.
5. Do **not** add tests unless the user asks (K7). Run the existing suite and report the real number.
6. Do **not** commit or push (K8). Do not create a branch (N18).

## 6. Close the loop

- Every section the `docs_sync` hook names is reconciled — that list is the reconcile set.
- **One** dated entry in `docs/status/agent-context.md` (not a second one anywhere else, ADR 0066).
- An ADR for the widened input, and for anything seam-shaped you hit (K1).
- `docs/constitution/product/map/` rows updated if a contract, surface or module edge moved.
- State plainly, to the user and in the ledger, anything you could not verify — especially G2 if the
  factory-pattern hypothesis stays unproven.

## 7. Open the session by telling the user

Which of G1–G5 your plan includes and which it defers, what the budget number is and why, and whether
G2 turned out to be ours or `codebase-memory-mcp`'s.
