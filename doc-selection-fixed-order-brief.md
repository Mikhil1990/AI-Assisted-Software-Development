# Brief — replace the model-ranked document order with one fixed rule

**Run this as `/tech-change` (docs → code → docs), plan-then-execute. Not a spec Mode A/B session.**
**Stream: `agent-context`.** One dated diary entry in `docs/status/agent-context.md` at close.
**Backend: SQLite is what runs.** Keep `db_postgres.py` in parity (ADR 0007 — both backends move
together), but nothing here needs a live Postgres check.

---

## 0. Why this exists

A review on 2026-09-18 checked the work from `product-brain-input-fix-brief.md` (ADR 0158, ADR 0159;
commits `3d93b07` + `1763297`) against a scratch SQLite DB loaded with the **real** mirrors of
`personalAgent` and this repo. The widening itself works — whole files only, every kept file
byte-identical to its mirror row, `scan_root` gone from the document, empty connections still named,
two assemblies from the same state give the same digest. Five defects did not:

| # | Defect | Reproduced result |
|---|---|---|
| 1 | `incidents/**` rows leak into the 01/03/12 corpus | adding `incidents/2026-09-18-outage.md` moved the **§01** digest (must not) and the file appeared in `doc_files` |
| 2 | The digest moves with the stored state unchanged | (a) ranker unavailable on run 1, available on run 2 → §01 digest moved; (b) delete + re-add the same repo (same `remote_url`/`scan_root`, new id) → cache row cascade-deleted → re-ranked → §01 digest moved. That re-opens the ADR 0143 redraft loop |
| 3 | Tier order is wrong | every root-level file is tier 1, and tier 1 sorts alphabetically — produced `AGENTS, CHANGELOG, CLAUDE, CONTRIBUTING, README`. On this repo the kept set was `CLAUDE.md`, `README.md` + 4 loose root briefs; **zero `docs/` files**; first `docs/` file at position 18 |
| 4 | Interview and deriver see different corpora over budget | clone-side `_repo_evidence` uses the fixed order with no ticked parts; DB-side uses model ranking + parts + product cap. Docs claim they "can never see different corpora" |
| 5 | Ticked parts ignored once a ranking is cached | cache key is the doc tree only; after ticking `android`, 0 android docs kept from cache vs 3 from a fresh order |

Defects 2, 4 and 5 all come from one thing: the LLM ranking pass (`doc_ranker`) and its cache
(`doc_selection_orders`, migration `0058`). The original brief had rejected an LLM triage pass;
the owner has now confirmed that decision — **the ranking is removed, not repaired.**

---

## 1. Decided — do not re-open

The owner decided these on 2026-09-18 after the review. They are closed; do not offer the other branch.

1. **No model ranking.** Delete the `doc_ranker` pass, its prompt, its client resolver, its cache
   table and its config key. Selection is a pure function of the stored mirror rows and the ticked
   parts. No LLM call anywhere in document selection.
2. **The fixed order** (replaces `doc_corpus._tier`), applied to every candidate:
   - **Excluded entirely:** any path starting `incidents/` — §11's corpus, never 01/03/12's.
   - **Tier 0** — files under a ticked part's `path` (ADR 0158 §4, kept). Inside: depth ascending,
     then path ascending.
   - **Tier 1** — **only** root-level files (no `/`) whose lower-cased name starts with one of, in
     this exact priority: `readme`, `agents`, `claude`, `contributing`, `changelog`. Inside: that
     priority index first, then path ascending. README is always first.
   - **Tier 2** — `docs/**`: depth ascending (shallowest first), then path ascending.
   - **Tier 3** — everything else, **including every other root-level file** (loose briefs, reports,
     notes). Inside: path ascending.
   - Remove the `self_describing` tie-break from tiers 0/2/3; it only exists in tier 1 now, as the
     priority index.
3. **Whole files, skip-and-continue** — unchanged from ADR 0158 §1: a file that does not fit is
   skipped and the next tried; nothing is ever truncated.
4. **Budgets unchanged**: `DOC_CORPUS_MAX_CHARS_PER_REPO = 120_000`,
   `DOC_CORPUS_MAX_CHARS_PRODUCT = 200_000`, product cap round-robin by order position.
5. **Under budget: include everything**, as today (no ordering work beyond the emit sort).
6. **Drop the cache table** with a new migration `0059` (the next free revision). It is a dead
   cache once ranking is gone; leaving an unused table is how schema rots.
7. **Both interview evidence builders use the same rule with the same ticked parts.** The clone-side
   `_repo_evidence` gets the connection's part paths (see §3 step 5). The one accepted difference: the
   repo pass reads one repository, so it applies the per-repo cap only, not the product cap. State
   that in the ADR and fix the docs that claim otherwise.
8. **Record it as a new ADR 0161** (next free number — `0160` is taken) that amends ADR 0158 §2
   (ranking + cache → fixed order) and records the incident exclusion and the tier-1 correction.
   ADR 0158 itself is append-only: do not edit its decision text. If the repo has an established
   convention for marking an amended ADR (check how earlier ADRs were annotated in the 2026-09-08
   supersession sweep, `docs/status/agent-context.md`), follow it; otherwise leave 0158 untouched.

**Out of scope** (name them in the ledger, add to `docs/status/backlog.md` as `(agent-context)` items):

- `omitted_doc_paths` is unbudgeted — on this repo it adds **56,916 chars** on top of the 200k cap.
  A count + short sample would do; not decided here.
- `sync_roster_from_parts` never removes blocks/realizations for un-ticked parts, and its `by_url`
  dict collapses two connections sharing a `remote_url` (the ADR 0143 scan-root split).
- `spec_status_rollup.py --check` exits 1 on phase-b/44 ("Status line is not in the machine-readable
  form") — from a different session's work in `3d93b07`. Report the exit code; do not fix it here.

---

## 2. Where the code is (verify line numbers before editing — they drift)

- `agent_core/doc_corpus.py` — `_SELF_DESCRIBING_PREFIXES` (~:67), `compute_tree_hash` (~:75),
  `_tier` (~:103), `fallback_order` (~:122), `normalize_order` (~:131), `select_under_budget`
  (~:154), `apply_product_budget` (~:184), `RANK_*` constants (~:60-62), `_RANK_SYSTEM` (~:217),
  `build_rank_request` (~:239), `rank_with_model` (~:259). Module docstring (~:1-24) describes the
  cache.
- `agent_core/agents/product_import.py` — `_doc_ranking_llm_client` (~:552), `_ranked_doc_order`
  (~:582), `_connection_doc_files` (~:619), `select_doc_corpus` (~:651), `_part_paths_by_url`
  (~:411), `_load_product_inputs` (~:753, product-budget block ~:790-800).
  `_connection_incident_files` and `_INCIDENTS_PREFIX` (~:680-705) — **do not touch** except to reuse
  the `_INCIDENTS_PREFIX` constant for the exclusion. Do not merge the two loaders (their docstrings
  say why).
- `agent_core/cli/onboard.py` — `_repo_evidence` (~:656, the `select_doc_corpus(..., order_for=...)`
  call ~:681), `run_understanding` `moment == "repo"` branch (~:804, calls
  `_repo_evidence(clone_dir, map_data or {}, repo_id, None)` — note `remote_url` is passed as `None`).
- `agent_monitoring/db_sqlite.py` / `db_postgres.py` — `get_doc_selection_order`,
  `upsert_doc_selection_order` (sqlite ~:3404-3450, postgres ~:2504-2551) and the cascade
  `DELETE FROM doc_selection_orders` inside `delete_repo_connection` (sqlite ~:1586, postgres ~:1544).
- `agent_monitoring/db.py` — the two router imports (~:86, ~:234, ~:313, ~:461).
- `agent_monitoring/migrations/versions/0058_doc_selection_orders.py` — the table being dropped
  (copy its `upgrade()` into the new migration's `downgrade()`).
- `config/config.example.json` — the `doc_ranker` agent entry (~:84-88) and the sentence about it in
  `agents._comment`. `config/local.json` is gitignored: **tell the user** to remove its `doc_ranker`
  entry too; do not edit it yourself unless they say so.

---

## 3. Steps

1. **Baseline.** `uv sync --extra dev --extra monitoring && uv run pytest` — record the count before
   the first edit. Last recorded: `673 passed, 12 skipped`. If different, say so before starting.
2. **Docs first (`/tech-change`):** write ADR 0161 (context = the five reproduced defects above,
   decision = §1, rejected = keep ranking with a better cache — it would still need the fixed order
   cached too and could never close #4). Run the rollup so `architecture/09`'s generated ADR index
   picks it up — never hand-edit the generated block.
3. **`doc_corpus.py`:**
   - Rewrite `_tier` to §1.2 exactly. Add the `incidents/` exclusion as a filter the selection
     applies before ordering (one place, so both evidence builders and the deriver get it).
   - Rename `fallback_order` → `selection_order` (it is no longer a fallback) and update every
     caller. Delete `normalize_order` if nothing else uses it after the cache is gone (grep first).
   - Delete `compute_tree_hash`, `RANK_SNIPPET_CHARS`, `RANK_MAX_CANDIDATES`, `RANK_MAX_RETURNED`,
     `_RANK_SYSTEM`, `build_rank_request`, `rank_with_model` — grep each for other callers first.
   - Rewrite the module docstring: pure, deterministic, no model, no cache.
4. **`product_import.py`:**
   - Delete `_doc_ranking_llm_client` and `_ranked_doc_order`.
   - `select_doc_corpus(files, part_paths)` — drop the `order_for` callback; it always uses
     `selection_order`. Keep it as the single shared entry point.
   - `_connection_doc_files` — no ranking, no cache; exclude `incidents/` (via the shared filter);
     `content_hash` no longer needs carrying if nothing reads it.
   - Fix docstrings that mention ranking, the cache, or "can never see different corpora".
5. **`onboard.py`:**
   - `_repo_evidence` takes `part_paths` and calls `select_doc_corpus(doc_files, part_paths)`.
   - In `run_understanding`'s `moment == "repo"` branch, look up the connection
     (`monitoring_db.get_repo_connection(conn, org_id, repo_id)`), pass its real `remote_url` instead
     of `None`, and pass `product_import._part_paths_by_url(conn, org_id, product_id).get(remote_url, [])`.
     If no parts are ticked yet (first onboard), that is `[]` — correct, not an error.
6. **Store:** delete `get_doc_selection_order`/`upsert_doc_selection_order` from **both** backends,
   their `db.py` router lines, and the cascade `DELETE` lines in both `delete_repo_connection`s.
7. **Migration `0059_drop_doc_selection_orders.py`** (`down_revision = "0058_doc_selection_orders"`):
   `upgrade()` drops the index then the table; `downgrade()` recreates them exactly as `0058` did.
   One migration this session, no more.
8. **Config:** remove the `doc_ranker` entry and its sentence from `agents._comment` in
   `config.example.json`.
9. **Grep gate** — must return nothing outside `migrations/versions/0058_*` / `0059_*` and dated
   ledger/ADR history:
   `grep -rn "doc_ranker\|rank_with_model\|_ranked_doc_order\|doc_selection_order\|compute_tree_hash\|RANK_MAX\|fallback_order\|order_for" agent_core agent_monitoring config scripts tests claude_plugin`
10. **Verify** (§4), then **close the loop** (§5).

---

## 4. Verification — external signal only, real repos, no fixtures

Run this script (scratch location, not in the repo) against a temp SQLite DB. Both real repos are
local: this repo and `../personalAgent`. Adjust call names if §3 renamed them.

```python
import sys, tempfile, json
from pathlib import Path
REPO = Path("/home/mikhil-shetty/Desktop/sdlcEngineering/AI-Assisted-Software-Development")
sys.path.insert(0, str(REPO))
from agent_monitoring import db
from agent_core.agents import product_import as pi
from agent_core.agents.onboarding import discover_doc_mirror_files
from agent_core import baseline_deriver as bd, doc_corpus as dc

ORG = "org-review"; conn = db.get_connection(Path(tempfile.mkdtemp()) / "m.db")
db.create_org(conn, ORG, "Review")
PID = db.create_product_profile(conn, ORG, id="pp-1", name="P", ontology_version=3)["id"]

def connect(rc, url, files):
    db.create_repo_connection(conn, rc, ORG, "github", url, "main", "ephemeral", None)
    db.replace_doc_mirror_files(conn, ORG, repo_connection_id=rc, files=files)

def digests():
    i = pi._load_product_inputs(conn, ORG, PID)
    out = {s: bd.compute_input_digest(s, bd.assemble_input_document(s, roster=i["roster"],
            connections=i["connections"], profile_answers=i["profile_answers"],
            clarifications=i["clarifications"]), bd.load_section_prompt(s)[2]) for s in ("01","03","12")}
    inc = pi._load_product_incident_inputs(conn, ORG, PID)
    out["11"] = bd.compute_input_digest("11", bd.assemble_input_document("11",
            incident_connections=inc["connections"]), bd.load_section_prompt("11")[2])
    return out, i

pa, _ = discover_doc_mirror_files(REPO.parent / "personalAgent")
me, _ = discover_doc_mirror_files(REPO)
# A: personalAgent alone
connect("rc-pa", "https://github.com/Mikhil1990/personalAgent", pa)
_, i = digests(); c = i["connections"][0]
print("A", len(c["doc_files"]), dc.doc_chars(c["doc_files"]), len(c["omitted_doc_paths"]))
# B: add this repo
connect("rc-me", "https://github.com/x/AI-Assisted-Software-Development", me)
d1, i = digests(); d2, _ = digests()
m = [c for c in i["connections"] if c["repo_connection_id"] == "rc-me"][0]
mirror = {r["file_path"]: r["text"] for r in db.get_doc_mirror_files(conn, ORG, "rc-me")}
print("B kept", [f["path"] for f in m["doc_files"]][:15], "whole:", all(mirror[f["path"]] == f["text"] for f in m["doc_files"]))
print("B order head", dc.selection_order([{"path": p, "text": t} for p, t in mirror.items()])[:8])
print("C1 stable", d1 == d2)
# C2: delete + re-add same repo under a new id
db.delete_repo_connection(conn, ORG, "rc-me"); connect("rc-me-2", "https://github.com/x/AI-Assisted-Software-Development", me)
d3, _ = digests(); print("C2 re-add keeps 01", d3["01"] == d1["01"])
# C4: incidents independence
pa2 = pa + [{"path": "incidents/2026-09-18-outage.md", "text": "# Postmortem\n\nDown."}]
db.replace_doc_mirror_files(conn, ORG, repo_connection_id="rc-pa", files=pa2)
d4, i = digests()
print("C4 11 moved", d4["11"] != d3["11"], "| 01 moved", d4["01"] != d3["01"],
      "| incident in doc_files", any(f["path"].startswith("incidents/") for c in i["connections"] for f in c["doc_files"]))
# T: tier-1 order
print("T", dc.selection_order([{"path": p, "text": ""} for p in
      ("README.md","AGENTS.md","CLAUDE.md","CONTRIBUTING.md","CHANGELOG.md","notes-brief.md","docs/a.md")]))
# P: ticked parts win, and the clone-side and DB-side selections agree for the same parts
files = [{"path": f"docs/{n:02d}.md", "text": "x"*20000} for n in range(10)] + [{"path": f"android/d{n}.md", "text": "y"*20000} for n in range(3)]
k1, _ = pi.select_doc_corpus(files, ["android"])
print("P android kept", sum(f["path"].startswith("android") for f in k1))
```

**Expected — every line must match; any mismatch means the change is wrong:**

| Check | Must print |
|---|---|
| A | `A 7 89620 0` — all 7 personalAgent docs whole, none omitted (numbers from the working tree on 2026-09-18; if `../personalAgent` changed since, the rule is: every file kept, 0 omitted) |
| B kept | starts `README.md`, `CLAUDE.md`, then `docs/…` files; **no loose root brief** (e.g. `deployment-model-fix-brief.md`) before any `docs/` file; `whole: True` |
| B order head | `README.md`, `CLAUDE.md`, then `docs/` shallowest paths |
| C1 | `True` |
| C2 | `True` — the ADR 0143 guarantee is back |
| C4 | `11 moved True \| 01 moved False \| incident in doc_files False` |
| T | `['README.md','AGENTS.md','CLAUDE.md','CONTRIBUTING.md','CHANGELOG.md','docs/a.md','notes-brief.md']` |
| P | `3` |

Also:

- `uv run pytest` — report the real count. Expected unchanged from the baseline; no test references
  the removed functions (checked 2026-09-18), so a drop means something else broke — explain it,
  don't absorb it. **Do not add tests (K7).**
- `uv run python -c "from agent_monitoring import db; db.get_connection(__import__('pathlib').Path('/tmp/x.db'))"`
  on a fresh path must migrate to head (`0059`) cleanly; then confirm `doc_selection_orders` does not
  exist (`sqlite3 /tmp/x.db ".tables"`).
- The §3 step 9 grep returns nothing outside the allowed places.
- `uv run python scripts/spec_status_rollup.py --check` — report the exit code. The phase-b/44
  failure is known and out of scope; any **other** drift is yours.

---

## 5. Close the loop

- Every section the `docs_sync` hook names is reconciled — that list is the reconcile set.
- `docs/constitution/product/map/`:
  - `02-module-graph.md` — the `agent_core/doc_corpus.py` row (~:64): no ranking, no cache, no
    `LLMClient`; and the `product_import.py` row's ADR 0158 sentence.
  - `04-data-contracts.md` — the corpus paragraph (~:1071-1077, remove "can never see different
    corpora" or make it true with the per-repo-cap caveat) and the `doc_selection_orders` table row
    (~:1444-1460): mark it dropped by `0059`.
  - `03-runtime-flows.md` — any flow step that mentions the ranking call.
- **One** dated entry in `docs/status/agent-context.md` (ADR 0066) — not a second one anywhere,
  no `direction-wedge.md` line. It must contain: the five defects and their before/after signals from
  §4, test count before/after, files touched, the owner's decision (recorded in ADR 0161), what was
  not verified, and the out-of-scope items added to the backlog.
- `docs/status/backlog.md` — the three out-of-scope items from §1.
- Tell the user to delete `doc_ranker` from their gitignored `config/local.json`.
- Every product redraws 01/03/12 once more after this (incidents out, order changed). Say so plainly
  — it is expected, once, not a regression.
- **Do not commit, push or branch** (K8, N18).

## 6. Open the session by telling the user

The baseline test count, the ADR number you will write (0161 unless taken by then), the migration
number (0059 unless taken), and anything in §2 whose line numbers or names no longer match the code.
Then execute without further questions unless something in §1 turns out to be impossible.
