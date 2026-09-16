# Fix brief — the deployment-model question must be derived, never asked

**Hand this file to the coding tool.** One `/tech-change` session, stream `frontend-ux` +
backend touch. Everything below was established in a debugging + vision conversation with the
product owner on 2026-09-17; the decisions in §3 are settled — implement them, do not re-open them.

---

## 1. Conversation summary — what happened and why

**The incident.** In the hosted web app's Product tab, the AI-led interview asked:
*"Should agent runs execute in your own infrastructure, or in ours?"* with options
`A / B / A-prime / Other`. The owner picked **Other** and typed
*"in our infrastructure which is gcp cloud"* → the backend answered
`422: deployment_model must be one of ['A', 'B', 'A-prime']` and the question stayed open.

**Confirmed evidence.** App Insights (`vyomgrid-dashboard`) shows the exact failure:
`POST /api/products/{product_id}/questions/{qid}/answer → 422`, 2026-09-16T22:25Z,
correlation `689f29a4db274454d7757bc6c471b229`.

**Root-cause chain (three stacked defects):**

1. **The question should never have been asked at all** (the real defect — see §3 D1).
   `deployment_model` is knowable from whether the org connected the plugin. ADR 0140's own
   field table already has a "written by the connect flows only — never asked" family
   (`repo_access_model`, `github_installation_id`, `ado_organization`, `ado_project`,
   `cloud_secret_binding`) — `deployment_model` was wrongly placed in the "AI proposal /
   question" family instead. That one wrong row caused the entire incident.
2. **The "Other" free-text path cannot answer an enum-backed fact.**
   `Product.tsx::QuestionCard` sends `{text}` → `_helpers.py::answer_product_question` passes
   the raw text as the fact value → `ingest_profile_answer` stores it (and **commits** —
   `db_sqlite.py::upsert_profile_answer` commits before write-through validates) →
   `_write_through_org_runtime_config` raises `HTTPException 422` because the value must satisfy
   `ALLOWED_DEPLOYMENT_MODELS` / migration `0026`'s DB `CHECK`
   (`deployment_model IN ('A','B','A-prime')`) / `TenantConfig.deployment_model: Literal["A","B","A-prime"]`.
   Store-before-validate also leaves a **half-state**: a free-text answer persisted in
   `product_profile_answers` while the question stays open. (Self-healing: the answer upserts
   on the same `(org, profile, field_key)` key, so a later proper answer overwrites it.)
3. **Raw internal codes shown to a human.** The AI interviewer was instructed by
   `agent_core/prompts/onboarding_interview/skills/cloud.md` ("options must be the literal
   `enum_values`... not a label") to emit `A / B / A-prime` as the visible options, and
   `QuestionCard` renders `options_json` verbatim — the ontology's `option_labels`
   (`A → "Your infrastructure"`, `B → "VyomGrid-hosted"`, `A-prime → "Hybrid"`) exist but are
   never applied on this card.

**Why the earlier Opus UI review (`product-tab-ui-ux-review.md`) missed it:** it is dated
2026-09-16 and scoped to units U1+U2 (`phase-b/40`: `ProfileQuestion.tsx`,
`ProductProfilePanel.tsx`, ontology v2) — the "Other" question card shipped later the same day
(U3 session E) and the five-step flow the day after (U5). The review also declared itself a
static code-and-CSS review that did not run the app. Lesson recorded, not re-litigated: a review
protects only the artifacts it names.

**Vision framing (why D1 restores the vision rather than patching it).**
`the-product-brain.md` §Problem 5: *"Prose does not dispatch."* A 3-position switch is correct
for `deployment_model` — but the direction must be *human language at the surface, machine
values at the boundary, translation always the platform's job.* The implementation inverted this:
it made the customer speak machine codes. `direction-wedge.md` already decided the execution
split: agents run as Claude Code skills on the customer's Claude Code (their tokens); the hosted
side keeps only light non-code model passes on Fireworks (ADR 0069). So:

- **A — "Your infrastructure"** = the org connected our plugin; personas work in Claude Code on
  their own machines, their tokens pay, results sync to the web app (machine → web app).
- **B — "VyomGrid-hosted"** = app-only org; personas (often on a phone) just press buttons —
  approve/reject/answer; all execution runs on VyomGrid infra, at VyomGrid's token cost.
- **A-prime — "Hybrid"** = a mix (Settings override only).

Gate loop (owner-confirmed): decisions/answers are collected through gates; a closed gate never
reopens by itself; the only way to send something back is a human action in the app.

---

## 2. Semantic of the fields (for the implementer)

| Field | Question it really answers | Source of truth |
|---|---|---|
| `cloud_provider` | Where does the customer's app live? (`azure/aws/gcp/other/none`) | genuinely askable — stays in the interview |
| `deployment_model` | Where do **VyomGrid's agents** execute — customer's runtime (their Claude Code tokens) or VyomGrid's hosted infra (our tokens)? | **derived**: plugin connected → `"A"`; not connected → `"B"` (default); `"A-prime"` only via Settings override |

---

## 3. Decisions made in the conversation (closed — do not re-open)

- **D1 — `deployment_model` is derived, never asked.** Plugin presence IS the switch. Remove it
  from the AI-led interview entirely; derive it in the connect flow; keep a manual Settings
  override (for hybrid/edge cases).
- **D2 — Labels, never codes, at every human surface.** `option_labels` from the ontology are
  applied by the platform wherever a value renders. The prompt rule "options must be the literal
  enum_values" is reversed: options are labels; the platform stores codes.
- **D3 — Free text stays first-class for questions that remain.** Where a remaining question
  targets an enum-backed write-through fact, the platform translates free text → enum at the
  boundary (LLM match is acceptable); if unmappable, a human-readable error leaves the question
  open. Never store free text into a dispatch-grade field.
- **D4 — Validate before store.** `ingest_profile_answer` must not commit an answer whose
  write-through will fail (kills the half-state).
- **D5 — Cost model unchanged:** mode A puts code-execution on the customer's Claude Code
  (their tokens); the hosted side's light passes stay on Fireworks (existing decisions — context only).

---

## 4. Implementation steps (in order)

1. **ADR first (append-only).** Create the next free `docs/decisions/0NN-*` ADR: "deployment
   model is derived from plugin presence, never asked" — amends ADR 0140 §1's field-table row
   for `deployment_model` (moves it to the connect-flow-written family), states D2/D3/D4 as the
   boundary rule. Do not edit ADR 0140 in place.
2. **Ontology v3:** move `deployment_model` to the connect-flow family — mirror exactly how
   `repo_access_model` is marked (`"asked": false`, keep `writes_through_to`). Check whether
   stored profiles pin `ontology_version` such that this is a data-only v3 edit or needs a v4 /
   migration — ADR 0140/VD4 and migration `0055` are the precedent; make the call in the ADR.
3. **Derive the switch:** in the plugin connect / org provisioning path, when a plugin
   connection is established for the org, write `deployment_model="A"` through the existing
   `upsert_org_runtime_config` validated path (preserving an explicit `"A-prime"` override).
   Default remains `"B"`. Find the exact hook by locating where `github_installation_id`-style
   connect-flow writes happen (ADR 0140 §1's "written by the connect flows only" family) and
   follow the same seam.
4. **Prompt:** `agent_core/prompts/onboarding_interview/skills/cloud.md` — remove
   `deployment_model` from the ask list (keep `cloud_provider`); reverse the "literal
   enum_values as options" rule: options are the `option_labels` strings, and note the platform
   translates back to codes.
5. **Question card (`Product.tsx::QuestionCard`) + API:**
   - render options through `option_labels` (source: ontology field, same spirit as
     `copy.ts::optionLabel`) so no raw code reaches the screen;
   - server: in `answer_product_question`/`ingest_profile_answer`, for an enum-backed
     write-through fact receiving free text, translate text → enum (LLM pass is fine); if
     unmappable → human-readable `422` ("pick one of the options — it changes your workspace
     settings"), question stays open;
   - **reorder:** run write-through validation before `upsert_profile_answer` commits (D4) so
     no half-state can persist.
6. **Data cleanup (hosted):** the org's `product_profile_answers` row for `deployment_model`
   currently holds the free text. One proper answer overwrites it (same upsert key); optionally
   note a one-line data fix in the session log instead of a migration.

## 5. Verification (external signals, real output)

- Baseline first: `uv sync --extra dev --extra monitoring && uv run pytest` — baseline is
  **669 passed**; report before/after counts.
- Frontend: `cd agent_monitoring/frontend && npx tsc --noEmit && npx vitest run`.
- Manual, hosted or local: Product tab no longer renders the deployment-model question;
  Settings → Runtime configuration shows the derived value with a human label; answering a
  remaining enum question with Other-text either translates or shows the friendly error — never
  the raw `must be one of [...]` string; the failed answer leaves no half-state (verify by
  re-answering and reading the stored value).
- The ADR's own evaluation criteria, pasted in its §Decision.

## 6. Docs close-out (this repo's rules — not optional)

- `docs/constitution/product/map/05-surface-map.md` and `04-data-contracts.md`: update the
  deployment-model row (derived-at-connect, never asked).
- `docs/status/backend-ui.md` Product section: one dated line.
- `docs/status/phase-b-implementation-log.md`: one dated entry — steps done by number, criteria
  verified by signal, test counts before/after, exactly what could not be verified.
- Never hand-edit anything between `<!-- BEGIN/END GENERATED -->` markers; regenerate via
  `scripts/spec_status_rollup.py --write` if a Status line changed.
- Reconcile every section the `docs_sync` PostToolUse hook names for each edited file.

## 7. Constraints

- All work lands on `main`; never create a branch (N18).
- No commit/push unless the owner asks (K8).
- Add no new tests unless the owner asks (K7); the existing suite must pass as-is.
- `agent_core/` never assumes the `claude` CLI is present (ADR 0031) — the derivation reads the
  **plugin connection record**, not a CLI probe.
