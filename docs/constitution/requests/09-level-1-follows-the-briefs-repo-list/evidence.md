# Evidence — request 09

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-01 · **By:** Claude Code · claude-sonnet-5-5

Scope: finding #12 ([product-brain-and-repo-docs-correction.md:73-74](../../../status/product-brain-and-repo-docs-correction.md)), group B4 (`:168`). No production snapshot taken (see UNKNOWN). Request 06's contract C9 marks #12 out of that request (`06-…/contract.md:50`); its evidence notes #12 only (`06-…/evidence.md:87-90`).

## SCENARIO TODAY

The owner gave no scenario; the rows follow the flow finding #12 describes (Shown on is `decider proposes`).

| Scenario step | What happens today | `path:line` |
|---|---|---|
| A work request is submitted | The intake route opens the level-1 gate in the same call, before any job runs | `agent_monitoring/api/_app.py:4968-4971` |
| Level 1 computes which repos to hand off to | A keyword join over the product's blocks, seams and realizations on the request text; reads no brief | `agent_monitoring/level_1.py:97-153`, `agent_monitoring/api/_helpers.py:2413-2431` |
| The brief is drafted | The `open-dossier` job writes it afterwards, including `touches.repos` | `agent_core/cli/dossier.py:448-452`, `agent_core/agents/product_understanding.py:65-70` |
| The PM opens the level-1 card | Shows the brief and the dispatch's repos side by side, from stored data | `docs/status/phase-b-implementation-log.md:11872` |
| The PM approves | One `repo_handoff` packet per repo in the ratified set (the computed set unless the PM trims it) | `agent_monitoring/api/_helpers.py:5523-5528,5583-5604` |

## KNOWN

- The ledger states finding #12 as: the brief said only personalAgent is touched; level 1 matched by keyword and cut a hand-off for both repos — `docs/status/product-brain-and-repo-docs-correction.md:73-74`.
- The ledger groups #12 as B4, "folded into B1's Mode A", one Mode B session — `docs/status/product-brain-and-repo-docs-correction.md:168`.
- Request 06 (B1) declared #12 out of its scope, as "a different stage and gate" — `docs/constitution/requests/06-design-gets-full-context/contract.md:50`.
- `compute_level_1_dispatch(conn, org_id, product_id, feature_description)` takes no brief argument — `agent_monitoring/level_1.py:97-99`.
- Its module docstring says it is a pure join, LLM-free, and never reads a repository's code index or a file path — `agent_monitoring/level_1.py:3-8`.
- It tokenises the description (tokens of 3+ characters) and matches them against each block's key, name, purpose and kind — `agent_monitoring/level_1.py:32-45,111-112`.
- When no block matches, it returns every block of the product, with a note saying so — `agent_monitoring/level_1.py:114-119`.
- When blocks match, it adds the provider and consumers of every seam a matched block touches — `agent_monitoring/level_1.py:120-134`.
- The repo list is the distinct `repo_connection_id` of the realizations of the touched blocks — `agent_monitoring/level_1.py:143,153`.
- The output is marked `over_inclusive: True` as a constant, by design ("an exact-but-wrong answer is the failure mode") — `agent_monitoring/level_1.py:11-14,161-163`.
- `open_level_1_for_dossier` passes the dossier's stored `request_text` as the description, "never a caller field" — `agent_monitoring/api/_helpers.py:2413-2431`.
- The gate is opened at submission in the intake route and in a re-open route — `agent_monitoring/api/_app.py:4971`, `agent_monitoring/api/_app.py:5368`.
- The brief is drafted later, in the `open-dossier` job, in the same LLM call that proposes the required personas — `agent_core/cli/dossier.py:168-174`, `docs/decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md:11-12`.
- The brief's `touches` is an object `{block_keys, seam_keys, repos, note}`, `repos` described to the model as "repos this feature likely touches" — `agent_core/agents/product_understanding.py:65-70`, `agent_monitoring/frontend/src/types.ts:910-915`.
- The stored brief carries `touches` unchanged from the model's output — `agent_core/cli/dossier.py:448`.
- A fast approval could race ahead of the job's computation; the job marks the persona set "being computed" so scope approval waits — `agent_core/cli/dossier.py:140-149`.
- The level-1 resolve path reads no `feature_brief_json` ("Review Note 8"), so its deterministic sentence stays LLM-free — `docs/status/phase-b-implementation-log.md:11872`, `agent_monitoring/api/_helpers.py:5687-5690`.
- The PM may trim the repo set at approval; the edit is filtered through the computed `dispatch.repos` ("trim or restore, never invent") — `agent_monitoring/api/_helpers.py:5520-5528`, `docs/decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md:66`.
- A dropped repo's hand-off is withdrawn and its queued level-2 job with it — `agent_monitoring/api/_helpers.py:5439-5447,5583`.
- Approval cuts one `repo_handoff` packet per repo of the effective set — `agent_monitoring/api/_helpers.py:5583-5604`.
- ADR 0177 §2 keeps the no-match fallback over-inclusive and labelled; an LLM matching pass was named as re-opening the closed LLM-free join — `docs/decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md:87-91`.
- The brief's `touches` "joins to the dispatch, it never duplicates it" per ADR 0194 — `docs/decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md:80`.
- Request 06's evidence records that the brief carries `touches` (files) and that level 1 resolves without reading the brief — `docs/constitution/requests/06-design-gets-full-context/evidence.md:87-90`.

## UNKNOWN

- Whether the brief's `repos` values are repo connection ids, repo names or free text, so whether they could be compared to `dispatch.repos` — searched: `agent_core/agents/product_understanding.py:65-70`, `agent_core/cli/dossier.py:440-452`, `agent_monitoring/frontend/src/types.ts:910-915` (the prompt says only "repos").
- Whether the personalAgent request in finding #12 produced a brief whose `repos` held one entry — searched: `docs/status/` for `touches` and `repos`; no production snapshot taken (`agent-cli proddb` not run).
- How often the brief and the dispatch disagree on repos across stored dossiers — searched: `docs/status/`; needs `agent-cli proddb`.
- Which product and repo connections the finding's request used, so whether the extra hand-off came from the keyword match or the no-match fallback — searched: `docs/status/product-brain-and-repo-docs-correction.md:73-74` (names only "both repos").

## CONFLICTING

- The ledger groups #12 under B1's Mode A ("folded into B1's Mode A") — `docs/status/product-brain-and-repo-docs-correction.md:168` · vs · B1's request 06 contract says #12 is out of that request — `docs/constitution/requests/06-design-gets-full-context/contract.md:50`.
- Level 1 is described as LLM-free and never reading the brief (Review Note 8) — `docs/status/phase-b-implementation-log.md:11872` · vs · the brief is the only place the model's repo list is stored, and it is written after the gate opens — `agent_core/cli/dossier.py:448`, `agent_monitoring/api/_app.py:4971`. (Two facts that do not fit together as the ledger states #12; no winner picked.)

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.

- [ ] <question> —
