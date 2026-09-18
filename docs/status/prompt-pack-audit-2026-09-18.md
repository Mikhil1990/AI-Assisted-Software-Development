# Audit — the product-brain prompt packs (`onboarding_interview/` + `baseline/`)

**Date:** 2026-09-18 · **Stream:** `agent-context` · **Read-only session** — no prompt, code, or
frontend file was changed. Every proposed edit below is a proposal in this report only.

**Question audited:** when the repo is read and understanding runs, does the pipeline (a) extract
every fact the product brain needs, and (b) draft documents that actually reflect the evidence —
or does evidence exist that the prompts never see / never use?

**Case grounding:** org `21fb7204-…` / product `personalAgent` (`Mikhil1990/personalAgent`), 8
successful `understand-product` runs, 3 onboardings. Ground truth read from
`../personalAgent/docs/00-product-brief.md`, `../personalAgent/docs/01-seed-app.md`.

---

## Part 1 — The evidence-plumbing map (Q3/Q4)

### Every template slot, what fills it, and when

**Interview pack** (`agent_core/prompts/onboarding_interview/`, `system.md` v3 + `user_template.md`).
Slots are filled in exactly one place: `_run_loop` (`agent_core/onboarding_interview.py:331-352`),
once per turn, with the same content every turn except what the model itself just produced.

| Slot | Filled by | Content | Repo pass | Cross-repo pass | Fit pass |
|---|---|---|---|---|---|
| `{{MOMENT}}` | `_run_loop` | `"repo"` / `"cross_repo"` / `"new_repo"` | ✅ | ✅ | ✅ |
| `{{REMAINING_REQUIRED}}` | `_run_loop:331` | every `asked=True` v3 field not in `existing_answers`, as `_field_block` JSON (key/question/type/enum_values, plus `item_fields` for `parts`) | ✅ | ✅ | ✅ |
| `{{ANSWERED_SO_FAR}}` | `_run_loop:335` | `existing_answers` **merged with this pass's own proposals so far** — note the loader passes *all* stored answer rows, `auto` ones included (`cli/onboard.py:789-792`), though `run_repo_pass`'s docstring says "non-auto" | ✅ | ✅ | ✅ |
| `{{ASKED_SO_FAR}}` | `_run_loop:316-319, 338` | question texts of the **open** questions the caller passed (`run_understanding` passes `status="open"` only, `cli/onboard.py:793`) plus questions asked earlier this pass | ✅ | ✅ | ✅ |
| `{{EVIDENCE}}` | repo: `_repo_evidence` (`cli/onboard.py:657-702`); cross: `_product_evidence` (`cli/onboard.py:705-731`); fit: both merged (`cli/onboard.py:843-853`) | see below | ✅ | ✅ | ✅ |
| `{{SKILL_GUIDANCE}}` | `_load_skill_files` (`onboarding_interview.py:188-197`) | full text of the skill files for this turn's gap topics, chosen by `_topics_with_gap` from `_TOPIC_FACT_KEYS` + `_FREEFORM_TOPICS_BY_MOMENT` | ✅ | ✅ | ✅ |

What `{{EVIDENCE}}` actually contains at each moment:

- **Repo pass** (mid-onboard, clone alive): `detect_answers` output; the mirrored corpus *of this
  repo* discovered clone-side and put through `product_import.select_doc_corpus` (post-ADR
  0158/0161 — whole files, per-repo budget 120k chars, ticked-part paths first); `config_file_names`
  — **names only**, never contents; the VD13 folder report (depth ≤ 3, ≤ 800 entries);
  `repo_connection_id`/`remote_url`. The codebase map is *passed in* but only `detect_answers`
  reads it — the map itself never reaches the prompt, and its entities carry no `language` (below).
- **Cross-repo pass** (`understand-product` click or first all-read, DB-side, clone gone): for each
  connection — `remote_url` + the **same** mirrored corpus the derivation reads, straight out of
  `_load_product_inputs` (the ADR 0158 fix), plus `omitted_doc_paths`; the roster's `blocks` and
  `seams`; the current drafted §01/§03/§12 text. **No folders, no config names, no `detected`, no
  codebase map, no endpoints** (ADR 0015 — no map stored hosted-side; accepted). The profile
  answers reach the model only via `{{ANSWERED_SO_FAR}}`, not via `{{EVIDENCE}}`.
- **Fit pass**: the new repo's docs read back from storage (its own mirror rows + persisted folder
  report; `detected: {}` — nothing is re-read, ADR 0141), plus the whole cross-repo evidence as
  `product_knowledge`.

**Baseline pack** (`agent_core/prompts/baseline/<01|03|05|10|11|12>/{system,user}.md`). Slots are
`{{SECTION}}` and `{{INPUT_DOCUMENT}}`, filled in `BaselineDeriver.derive`
(`agent_core/baseline_deriver.py:489-493`) with `canonical_json` of the section's input document.
Input documents are assembled by `assemble_input_document`:

- **01/03/12** — `_product_input_document` (`baseline_deriver.py:198-287`), fed by
  `_load_product_inputs` (`product_import.py:680-771`): `product_profile` (all valid-v3 profile
  answers, `auto` ones included), `repositories[]` (per repo: the mirrored corpus under both
  budgets, `omitted_doc_paths`, **empty list preserved**), `blocks`/`seams`/`realizations` (the
  roster, projected identically to §05), and **`clarifications`** — every *answered non-fact*
  interview question and its answer.
- **05** — `_roster_input_document` (blocks/seams/realizations only).
- **11** — `_product_incident_document`: every connection + its whole mirrored `incidents/**`
  corpus, uncapped (deliberate, ADR 0158 §7).
- **10** — raises: §10 has no agent producer any more (ADR 0136 §2; hand-authored).

**Gating:** every baseline section runs the ADR 0048 input-digest gate (digest-match → skip, no
LLM call, no version bump). The interview has no digest and none is needed — it runs only on the
three moments, never on a push (ADR 0141 §2).

### Q4 — does the cross-repo moment run the interview prompts?

**Yes.** `run_understanding(..., "cross_repo")` runs `run_cross_repo_pass` — the same
`system.md`/`user_template.md` — *before* `sync_roster_from_parts` + the derivation
(`cli/onboard.py:818-832`). So facts *do* get a proposal/ask moment after docs improve (the admin's
"Re-run understanding" button re-runs it too). Two caveats the table above makes visible:

- the cross-repo pass sees the roster **as it was before this run's `sync_roster_from_parts`**
  (evidence is built at line 819, sync happens at 829) — one run stale on blocks/seams;
- what it can propose is bounded by skill-topic coverage (Part 2, F1) and by what its evidence
  slot carries (Part 3, F3).

---

## Part 2 — Coverage of the brain (Q1, Q2)

### Q1 — v3 ontology fields vs. the interview's mechanisms

`agent_core/ontology/product_ontology.v3.json`, loaded by `loader.py`. Mechanisms per field:
**D** = `detect_answers`, **T** = a skill topic maps its `fact_key` in `_TOPIC_FACT_KEYS`
(`onboarding_interview.py:148-158`), **Q** = askable (`asked=True`).

| Field | Required | Asked | Detectable | Skill topic | Fills today |
|---|---|---|---|---|---|
| `product_name` | yes | ✅ | — | ✅ product-context | proposal / question |
| `product_description` | yes | ✅ | — | ✅ product-context | proposal / question |
| `parts` (repo_url, path, role, build/test_command, produced_by) | yes | ✅ | — | ✅ repos-and-parts | proposal / question (+ `detected` build/test hints in evidence) |
| `cloud_provider` | yes | ✅ | — | ✅ cloud | question / proposal |
| `observability_provider` | yes | ✅ | — | ✅ observability | question / proposal |
| `ticketing_system` | yes | ✅ | — | ✅ ticketing | question / proposal |
| `alerting_channel` | no | ✅ | — | ✅ observability | question / proposal |
| `slack_workspace`, `notification_channel`, `confluence_space`, `notion_workspace` | no | ✅ | — | ✅ team-tools | question / proposal |
| **`primary_language`** | no | ✅ | ✅ | **❌ none** | **detection only — silently unfillable when detection misses** |
| `repo_access_model`, `cloud_secret_binding`, `github_installation_id`, `ado_organization`, `ado_project` | no | ❌ connect-flow only | — | — | connect flows (deliberate, ADR 0140 §1) |

**The `primary_language` hole is structural, and it is the production bug.** `_topics_with_gap`
(`onboarding_interview.py:175-185`) loads a fact-keyed topic only when one of *its* keys is still
remaining. No topic maps `primary_language`, so when it is the only field left open,
`gap_topics` is empty, the loop breaks **before the first LLM call** (`_run_loop:326-328`), and
the field is never proposed and never asked. Detection is its only path, and detection has two
independent defects:

1. **The entity branch is dead code.** `detect_answers` reads `entity.language`
   (`onboarding_interview.py:80`), but the map generator emits entities as
   `{"name", "file", "type", "fields"}` only (`context/codebase_map_project.py:278`) — no
   `language` key exists anywhere in a produced map.
2. **The manifest fallback checks the root only** (`onboarding_interview.py:83-86`). personalAgent's
   manifests are `backend/pyproject.toml` and the Android gradle files — nothing at root, so
   neither `pyproject.toml` nor `package.json` fires. The mirror's own words — "Android client in
   Kotlin. Backend in Python + FastAPI" (`docs/01-seed-app.md` §2) — were in `{{EVIDENCE}}` post-0158,
   but no skill guidance ever told the model that `primary_language` is its to propose, and the
   remaining-fields block alone did not produce a turn. Result: `None → "__unknown__"` ratified.

Also by the way: `detect_answers`' other keys (`package_manager`, `build_command`,
`test_command`, `ci_provider`, `pipeline_config_path`) have no v3 home and are dropped from
proposals (`_auto_detect_proposals` skips unknown keys) — they survive only as `"detected"` text
inside `{{EVIDENCE}}`, which the `delivery`/`repos-and-parts` skills do tell the model to fold into
a `parts` proposal. That part works as documented.

### Q2 — arc42 section coverage

Covered by prompts today: **01, 03, 05, 10, 11, 12**. **02/04/06/08/09 have no prompt and no
drafting agent — by design** (CLAUDE.md §8 "Still absent"; excluded from findings). Of the covered
set, note that **10 is an orphan**: its prompt describes a Feature Build test-run input that
nothing assembles any more (`assemble_input_document("10", …)` raises, ADR 0136 §2) — it is
reachable only if a future caller re-wires it. Kept as cosmetic drift below, not a finding against
coverage.

---

## Part 3 — Findings, ranked

### 🔴 Critical

**F1 — `primary_language` (the only untopic'd askable field) is structurally unfillable when
detection misses.** *Evidence:* `_TOPIC_FACT_KEYS` has no key for it; `_topics_with_gap` therefore
returns no gap when it is the only remaining field; `_run_loop` exits with 0 LLM calls
(`onboarding_interview.py:175-185, 325-328`). Both detection branches miss the actual personalAgent
repo shape (dead `language` entity key; root-only manifests). *This is the exact prod failure: the
prompt could not have proposed it because no turn was ever spent on it.* Suggested fix (prompt +
tiny code):
- Add to `product-context.md` (or a new `stack.md`): a "## What is worth knowing" entry for
  `primary_language`, mapping it in `_TOPIC_FACT_KEYS` to that topic.
- Belt: in `_topics_with_gap`, treat *any* remaining askable field as a gap for its moment (or add a
  catch-all freeform topic).
- Suggested skill text: *"`primary_language`: propose the language(s) the docs state outright
  ('Android client in Kotlin. Backend in Python + FastAPI' → propose `Kotlin`/`Python` with the
  document path as evidence); ask only when the corpus is silent and no manifest was detected."*
  (Detection hardening — walk `**/pyproject.toml` one level deep, or emit `language` in map
  entities — is a code change and needs its own decision; named, not proposed here.)

**F2 — §05 is never drafted on the Product-tab path, even though ADR 0159 says it now has a
roster.** *Evidence:* `run_understanding` cross_repo/new_repo runs `sync_roster_from_parts` then
`derive_product_sections_from_inputs` (`cli/onboard.py:829-831`), which derives **01/03/12 + 11
only** (`product_import.py:873`, `1041-1066`). `derive_section_05_from_roster`'s only callers are
the ordered `import-product` run (`product_import.py:513`) and the `seam_change` approval resolve
(`_helpers.py:3831-3839`). map/05's own row for `understand-product` confirms the stored sections
are "01/03/12/11" — no 05. ADR 0159 §2's consequence sentence ("Both §05 and 01/03/12 therefore
read the roster in the same run") holds for the roster, not for the §05 *prose*: a customer who
never runs `import-product` gets blocks in the tree and seams nowhere, and no §05 at all.
*Suggested fix (code, one line in `run_understanding` after `sync_roster_from_parts`):
`derive_section_05_from_roster(conn, org_id, product_id, llm_client=llm_client)` — plus a map/05
row update. Flagged as the one finding that is a seam-adjacent code gap, not a prompt edit.*

### 🟠 Should-fix

**F3 — Six of nine skills point at evidence the pipeline never delivers; only the corpus-based
ones can actually fire "propose without asking".** File-by-file (Q5):

| Skill | "Where evidence usually is" says | The evidence slot actually carries | Verdict |
|---|---|---|---|
| `product-context.md` | the `docs` corpus, read all of it | the corpus (post-0158), verbatim | ✅ matches |
| `repos-and-parts.md` | manifests' `[tool.*]`/`scripts` **contents**, folder list | folder list + manifest **names only** + `detected` hints | ⚠️ half — names/folders match, contents don't |
| `delivery.md` | CI YAML `run:` steps, Dockerfile CMD | config file **names only** | ❌ contents never delivered |
| `cloud.md` | `*.tf`/`*.bicep` contents, `.env.example` names | config **names** (azure-pipelines.yml etc.) + corpus | ❌ infra-as-code & `.env.example` never mirrored (`DOC_MIRROR_EXTENSIONS` is `.md/.mdx/.txt/.rst` only) |
| `observability.md` | dependency manifest **contents**, `.env.example` DSNs | manifest names + corpus mentions | ❌ mostly undeliverable |
| `ticketing.md` | commit-message patterns, `.github/ISSUE_TEMPLATE`, `.jira` config | none of these (no git history, no dot-files, names only) | ❌ undeliverable |
| `how-repos-connect.md` | "each repo's **detected endpoints** (already read, from the codebase map)" | no map, no endpoints at either moment | ❌ the named source does not exist in the pipeline |
| `team-tools.md` | `.env.example` webhook URLs; doc mentions | corpus mentions yes; `.env.example` no | ⚠️ half |
| `data-and-compliance.md` | `SECURITY.md`/`COMPLIANCE.md`/`docs/compliance/` (mirrored ✅); schema/migration **contents** | corpus yes; schema files no | ⚠️ half |

The practical effect is one-directional and quiet: every "propose without asking when" trigger
keyed to an undeliverable source **never fires**, so the interview's only live paths become the
corpus and the config-name list — everything else degrades into a question for the admin. That is
the *second* root of the personalAgent pattern ("asked what the mirror already answered"): after
0158 fixed the corpus, the proposal triggers for stack/cloud/observability/ticketing still mostly
cannot propose because the evidence they were written for is not in the slot.
*Suggested fix (prompt, per skill — proposal):* rewrite each "Where evidence usually is" section to
name **only** what the slot carries — the `docs` corpus, `config_file_names`, the folder report,
`detected`, the roster/blocks at cross-repo — and demote file-content reading to "if you cannot see
it, ask"; or, if the proposes should really fire, widen the slot (small manifest/`.env.example`
*contents* under a budget) as its own decision. Do **not** leave the skills naming sources the
model can never see — that is ADR 0158's "asserting an absence" failure in proposal form.

**F4 — The baseline 01/03 prompts describe the input document as having "four parts" and never
mention `clarifications` — a key the loader feeds and ADR 0140 §2/§4 says is passed to drafting.**
*Evidence:* `_product_input_document` returns a fifth key `clarifications`
(`baseline_deriver.py:280-286`); `derive_product_sections_from_inputs` passes it for all of
01/03/12 (`product_import.py:1027-1038`); the 01 and 03 system prompts each say "It has four
parts" and enumerate profile/repositories/blocks+seams/realizations only; §12's prompt likewise
never names it. The model receives an undescribed JSON key and no instruction to use it.
*Suggested sentence for all three prompts:* "- `clarifications` — answers the owner gave to
open-ended interview questions that had no profile field. Treat them as the owner's own words about
this product; use them, and never contradict them."

**F5 — The interview system prompt has no identifier-verbatim rule and no source-citation
requirement, so the §03 `Mikhel1990` failure mode is still open on the *proposal* side.** *Evidence:*
ADR 0158 §6 added "copy every identifier character-for-character" to the 01/03/12 prompts (v5) —
the interview's `system.md` (v3) has no equivalent, and its output contract's `"evidence": "<why>"`
is a free-text *reason*, with no requirement to name the source document/path/row. A proposal for
`product_name`/`parts.repo_url`/`slack_workspace` retyped from the corpus can corrupt an identifier
exactly the way §03 did, and the confirm step has no citation to check it against. *Suggested
edits (proposal):* to `system.md` — "Copy every identifier (URLs, paths, workspace/space names,
product names) character-for-character from the evidence; never retype one from memory"; and in the
JSON contract, `"evidence": "<why>, naming the source document path or evidence field>"`.

**F6 — `{{ASKED_SO_FAR}}` excludes answered questions, so an answered question can be re-asked on
the next pass.** *Evidence:* `run_understanding` passes only `status="open"` rows
(`cli/onboard.py:793`); `_run_loop` dedupes against those plus this pass's own questions. A
free-form question answered on 17 Sep is invisible to the 18 Sep re-run — its answer survives in
the derivation's `clarifications`, but nothing stops the model from posing it again.
*Suggested fix (small code):* pass all questions (any status) as `asked_questions`; the
already-asked-text set is the only use made of them.

**F7 — The cross-repo pass sees a one-run-stale roster.** *Evidence:* `_product_evidence` is built
at `cli/onboard.py:819` *before* `sync_roster_from_parts` at 829, so on the first
`understand-product` run the interview is shown `blocks: []`/`seams: []` while the §01/03/12
drafted minutes later in the same call see the fresh roster. `how-repos-connect` guidance leans on
"the parts list already proposed" (which is in `{{ANSWERED_SO_FAR}}`), but the roster-shaped
evidence lags. *Suggested fix (code, reorder):* call `sync_roster_from_parts` before building
`product_evidence` — it is idempotent (ADR 0159 §4).

### 🟡 Cosmetic

**F8 — Skill-file `prompt_version` markers are decorative.** No code parses them
(`_PROMPT_VERSION_RE` is applied to `system.md` only); questions record the system prompt's
version (`onboarding_interview.py:421`), so an edited skill file silently changes behavior under
the same recorded `prompt_version: 3`. ADR 0140 §3 says each skill "carries a `prompt_version`" —
nothing consumes it. Suggested: fold the loaded skills' versions into the question rows, or note
in the skills' README that the marker is documentation-only.

**F9 — `{{ANSWERED_SO_FAR}}` includes `produced_by='auto'` rows although `run_repo_pass`'s
docstring says "non-auto"** (`cli/onboard.py:789-792`). Behavior is right (prevents re-proposal),
the label "Already answered" slightly overstates — an unconfirmed proposal is rendered as an
answer. Suggested: docstring fix, or key the block by produced_by in the template text.

**F10 — The §10 prompt is an orphan.** It describes a Feature Build test-run input document that
`assemble_input_document` now refuses to build (ADR 0136 §2); its only path to execution is a
future re-wiring. Harmless, but it is the one prompt whose "You are given" paragraph describes an
input that no code path can assemble. Suggested: one comment line in the file pointing at ADR 0136 §2.

### Deliberate by design — recorded, not flagged

- Seams empty on the understand-product path (ADR 0159 §3 — no map hosted-side; inventing them is
  worse). *(But see F2: §05 should still be drafted from the seam-less roster.)*
- "I don't know" is `answered` with NULL answer fields; a dismissed fact-bound question posts
  `unknown=True` (ADR 0140 VD8, ADR 0155 §2/§4 — `answer_product_question` implements both,
  `_helpers.py:2753-2820`).
- §02/04/06/08/09 have no drafting agents (CLAUDE.md §8).
- Connect-flow fields (`repo_access_model`, `cloud_secret_binding`, `github_installation_id`,
  `ado_*`) are `asked=false` — never proposed, never asked (ADR 0140 §1).
- `detect_answers` keys with no v3 home are dropped (documented in the docstring).
- §11 reads the whole `incidents/**` corpus uncapped, and independently of 01/03/12 (ADR 0158 §7).
- §10 is hand-authored, not derived (ADR 0136 §2).

---

## Part 4 — The fact→fill table (Q8)

Every fact the product brain consumes downstream, and the mechanism that can fill it today:

| Fact / section | Downstream consumer | Filled today by |
|---|---|---|
| `parts` (repo_url, path, role, build/test) | import order; `sync_roster_from_parts` → blocks → §05; doc-corpus tier-0 ordering | interview proposal (`repos-and-parts`) → human confirm ✅ |
| `cloud_provider` | `org_runtime_config` write-through → cloud connectors | interview (`cloud`) — proposal triggers mostly undeliverable (F3) ⚠️ |
| `observability_provider` | info-only today (verified in `_helpers.py:2711-2716`) | interview (`observability`) — same ⚠️ |
| `ticketing_system` | change-impact / feature-planning (intent) | interview (`ticketing`) — same ⚠️ |
| `product_name`, `product_description` | §01/03/12 `product_profile` | interview (`product-context`) + corpus ✅ |
| `primary_language` | `consumed_by` names `codebase_map_project` — **nothing actually reads it** (grep-verified) | **NOTHING reliable** — detection only, both branches miss real repos; no skill topic, so no turn is ever spent (F1) 🔴 |
| `alerting_channel`, `slack_workspace`, `notification_channel`, `confluence_space`, `notion_workspace` | integrations (aspirational per `consumed_by`) | interview (`team-tools`/`observability`) ✅ |
| Free-form clarifications | §01/03/12 input document (`clarifications`) — but prompts never name the key (F4) | interview free-form question → answer → drafting ⚠️ |
| Blocks + realizations | §05, §01/03/12 realizations | `import-product` or `sync_roster_from_parts` (from `parts`) ✅ |
| Seams + consumers | §03, §05 | `import-product` only; **NOTHING on the Product-tab path** — by design (ADR 0159 §3), surfaced here for completeness |
| Mirrored corpus | §01/03/12 docs, §05 no, interview `{{EVIDENCE}}` | D7 mirror → `select_doc_corpus` ✅ (fixed by 0158/0161) |
| `incidents/**` corpus | §11 | D7 mirror → `_connection_incident_files` ✅ (empty → honest skip) |
| §01, §03, §12 | baseline_sections | corpus draft, digest-gated ✅ (prompts name the corpus, omitted paths, verbatim ids) |
| §05 | baseline_sections | **NOTHING on the Product-tab path** (F2) 🔴 |
| §11 | baseline_sections | corpus draft ✅ |
| §10 | baseline_sections | NOTHING (by design — hand-authored, ADR 0136 §2) |
| §02/04/06/08/09 | — | NOTHING (by design — no drafting agents) |

---

## Part 5 — Versioning (Q7)

- `prompt_version` markers are present and syntactically consistent everywhere: interview
  `system.md` = 3; baseline 01=5, 03=5, 05=2, 10=2, 11=4, 12=4 (01/03/12 bumped by ADR 0158's
  consequences, as recorded); skills carry their own (see F8 — unread).
- The baseline side has the full ADR 0048 no-churn rule and it is intact: deterministic input
  documents, stable-key sorting at the loader, `compute_input_digest` over canonical JSON +
  prompt version, digest-match → skip (correctness + cost layers, `product_import.py:975-1025`,
  `derive_section_05_from_roster:826-831`).
- The interview has no digest — correct by design (it runs on the three moments only, never on a
  push; ADR 0141 §2). Its re-run churn is bounded by "don't re-ask/re-propose" filters, modulo F6.

---

## Part 6 — Verdict

**Do these two prompt packs, as fed by today's code, build a complete product brain and collect
the answers we need? No — but the distance to yes is small, and most of it is prompt work.**

What is genuinely fixed since the personalAgent failures: the corpus reaches both the derivation
and the interview (ADR 0158/0161), the baseline prompts carry the honesty + verbatim-identifier +
omitted-docs rules, the roster is written on the customer path, and the confirmation machinery
implements 0140/0148/0155 exactly.

The shortest list of changes that gets to yes:

1. **Give `primary_language` a fill path** — map it to a skill topic (or treat any remaining
   askable field as a gap), and harden or bypass its detection. *(F1 — prompt + a few lines of
   code; closes the ratified `__unknown__` hole.)*
2. **Draft §05 on the understand-product path** — one `derive_section_05_from_roster` call after
   `sync_roster_from_parts`. *(F2 — one line of code; the roster exists, its section doesn't.)*
3. **Rewrite the six undeliverable skills' "where evidence usually is" to name only sources the
   evidence slot carries** — or decide, as its own unit, to widen the slot with small manifest/
   `.env.example` contents. *(F3 — prompt-only option available today.)*
4. **Three prompt sentences:** name `clarifications` in the 01/03/12 prompts (F4); put the
   identifier-verbatim rule and a source-citation requirement into the interview system prompt
   (F5); pass all question statuses into `{{ASKED_SO_FAR}}` (F6, one line of code).

Items 1–4 close every Critical and Should-fix finding. Nothing here re-opens a settled ADR.

**Not verified (said plainly):** the production database was not queried directly — the prod facts
(`primary_language = "__unknown__"`, the §01 sentence, `Mikhel1990`, 6 mirror rows) are taken from
ADR 0158's recorded evidence and the session brief. The 8-run/3-onboarding counts were not
independently reproduced. No tests were run (read-only session; no code changed), and the
codebase-memory graph was not consulted — all findings are from direct file reads, with paths and
line numbers cited inline.
